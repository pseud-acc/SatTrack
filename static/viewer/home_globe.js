// The home page's live globe (front-page refresh, the owner's pick B · Balanced, split hero L1; D-103).
//
// The tracker's Earth (imagery, night shade, city lights, sky, Sun, the Moon at three times its size, rim glow, D-090)
// and the tracker's own worker (worker.js), working positions out from the same objects dataset and the same starting
// filters as the tracker. The page loads it last (assets/14_home.js), and it fades in once its sky pictures and first
// positions are in.
//
// Opening (owner, 17 Dec 2026: "Should start on a view that reveals the milkyway, sun and moon early on (within
// 2-3s)", then "the initial zoom out is too far - move it closer and slower"): it appears on a still view from a little
// beyond the Earth (the Earth a quarter of the frame) that frames the Earth and the Sun against the Milky Way, and at
// once begins one slow move in towards the sunlit side, the view passing the Moon on the way (one view holds all three
// when they fit; revealPlan), then turns slowly. With reduced motion asked for, it stays on the first view, still.
//
// Points (owner, 17 Dec 2026: "Too many satellites so it obscures the earth", then variant "B" of the two tried): every
// working satellite, small and faint, all alike (no ring, no larger dots). Low Earth orbit and the geosynchronous belt
// only (the spec in the config; owner, 17 Dec 2026: "MEO makes it look messy").
//
// It takes no input and has no controls: the link around it opens the tracker. It refreshes the positions every 2 s
// while on screen and the tab is visible, and stops (worker ended, Cesium destroyed) once the page goes.
// After PR #185 merges, the Moon, rim and city lights come from its shared globe_look.js instead of the copy below.
import { softwareRenderer } from "./viewer.js";

const EARTH_LOOK = { brightness: 0.55, contrast: 1.2, saturation: 0.8, gamma: 1.1 };
const NIGHT_SHADE = 0.9;
const nightLevel = (shade) => 1 - 0.7 * shade;
const LIGHTS_LOOK = { brightness: 2.1, contrast: 1, saturation: 1, gamma: 1, hue: 0, alpha: 1 };
const SOFTWARE_RESOLUTION_SCALE = 0.74;   // as on the tracker (D-090)
const REFRESH_MS = 2000;                   // positions every 2 s; a satellite in low orbit moves ~15 km in that time
// End views over land (lon, lat of the view's centre, degrees): Europe and Africa, South and East Asia, the Americas
const LAND_VIEWS = [{ name: "europe-africa", lon: 15, lat: 20 }, { name: "asia", lon: 100, lat: 25 },
                    { name: "americas", lon: -80, lat: 10 }];
const SPIN = 0.00004;                      // radians per ms: about one turn every 4 minutes at the lit view's distance
// The opening, slower and closer (owner, 17 Dec 2026: "the initial zoom out is too far - move it closer and slower")
// and "Pause before zoom in is too long. It should start slowly zooming in straight away": one slow, continuous move
// from the first frame, easing in and out
const MOVE_S = 10;
const REVEAL_FOV = 80, VIEW_FOV = 60;      // degrees across the wider side of the frame
const REVEAL_DISTANCE = 3.5e7;             // m from the Earth's centre: the Earth about 21° across, a quarter of the frame
const START_MARGIN = 1.4;                  // the opening starts at least this many times the turning view's distance
const END_FIT = 0.6;                       // the turning view: the Earth's disc spans this share of the shorter half-side
const DEG = Math.PI / 180;
const RIM_SHADER = `
uniform sampler2D colorTexture;
uniform float metresPerPixel;
in vec2 v_textureCoordinates;
void main() {
  vec4 base = texture(colorTexture, v_textureCoordinates);
  out_FragColor = base;
  vec4 eye = czm_inverseProjection * vec4(v_textureCoordinates * 2.0 - 1.0, -1.0, 1.0);
  vec3 dir = normalize(eye.xyz / eye.w);
  vec3 centre = (czm_view * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
  float along = dot(dir, centre);
  if (along <= 0.0) { return; }
  vec3 nearest = dir * along - centre;
  float height = length(nearest) - 6371000.0;
  float outer = max(60000.0, 3.0 * metresPerPixel);
  float inner = max(15000.0, 1.25 * metresPerPixel);
  float glow = height >= 0.0 ? exp(-height / outer) : exp(height / inner);
  float lit = smoothstep(-0.25, 0.35, dot(normalize(nearest), czm_sunDirectionEC));
  float room = 1.0 - max(base.r, max(base.g, base.b));
  out_FragColor = vec4(base.rgb + vec3(0.30, 0.56, 1.0) * (glow * room * mix(0.10, 0.55, lit)), base.a);
}`;

const token = (name, fallback) => (getComputedStyle(document.documentElement).getPropertyValue(name) || "").trim() || fallback;
const S = window.sattrackHomeGlobe = {};

function hasWebGL() {
  try { const c = document.createElement("canvas"); return !!(c.getContext("webgl2") || c.getContext("webgl")); } catch (e) { return false; }
}

function fail(root, error) {
  S.error = String(error);
  const msg = root.querySelector(".st-fp-globe-msg");
  if (msg) msg.hidden = false;
  root.classList.add("is-off");
}

const narrowScreen = () => Math.min(window.innerWidth || Infinity, (window.screen && window.screen.width) || Infinity) < 768;

// The six sky faces, fetched and decoded before the globe is shown, so the Milky Way is there when it fades in
function loadSky(base) {
  const folder = narrowScreen() ? "nasa-1k" : "nasa-2k";
  const faces = { positiveX: "px", negativeX: "mx", positiveY: "py", negativeY: "my", positiveZ: "pz", negativeZ: "mz" };
  return Promise.all(Object.entries(faces).map(([k, f]) => {
    const img = new Image();
    img.src = `${base}${folder}/${f}.jpg`;
    return img.decode().then(() => [k, img]);
  })).then((pairs) => ({ folder, sources: Object.fromEntries(pairs) }));
}

// The opening views, from one place beyond the Earth: the Sun and the Moon are shown by where the camera looks, not by
// pulling far back. s, m: unit vectors from the Earth to the Sun
// and the Moon (Earth-fixed). When the Earth, the Sun and the Moon fit one frame (the Moon near the Sun
// in the sky) there is one view; otherwise the first view frames the Earth and the Sun and a second the Earth and the
// Moon, which the move passes through; when the Moon is too far round to fit (near full Moon, and more often the
// smaller `stage` is) it is left out.
// Returns {position, fov (radians), views: [{direction, up, sun, moon}]} (sun, moon: in that frame).
const MOON_KM = 384400;
function revealPlan(C, s, m, wide, stage = 1) {
  const V = C.Cartesian3, unit = (v) => V.normalize(v, new V());
  const add = (a, b) => V.add(a, b, new V()), scale = (a, k) => V.multiplyByScalar(a, k, new V());
  const angle = (a, b) => Math.acos(Math.max(-1, Math.min(1, V.dot(a, b))));
  // stage: the share of the half-frame left clear of the page's text (1: all of it), so the views fit what shows
  const fov = REVEAL_FOV * DEG, reach = Math.atan(stage * Math.tan(fov / 2)) - 5 * DEG, earthR = Math.asin(6.371e6 / REVEAL_DISTANCE);
  const moonAt = scale(m, MOON_KM * 1000);
  const seen = (e) => unit(V.subtract(moonAt, scale(e, -REVEAL_DISTANCE), new V()));   // the Moon from the camera
  let e = unit(add(s, m));                                        // the Earth half-way between them, as the camera sees
  for (let k = 0; k < 3; k++) e = unit(add(s, seen(e)));
  // the Earth and the Sun share the first view when the Sun is at most `limit` from the Earth as the camera sees them;
  // with the Moon too far round for that (near full Moon), keep the Earth that far from the Sun and leave the Moon out
  const limit = 2 * (reach - earthR);
  if (angle(e, s) > limit) {
    let toward = V.subtract(m, scale(s, V.dot(s, m)), new V());
    toward = V.magnitude(toward) < 1e-6 ? unit(V.cross(s, V.UNIT_Z, new V())) : unit(toward);
    const a = limit;
    e = unit(add(scale(s, Math.cos(a)), scale(toward, Math.sin(a))));
  }
  const position = scale(e, -REVEAL_DISTANCE), moon = seen(e);
  const view = (v, target) => {
    let axis = V.subtract(target, scale(v, V.dot(target, v)), new V());   // the Earth-to-target line across the frame
    axis = V.magnitude(axis) < 1e-6 ? V.UNIT_Z : unit(axis);
    const up = wide ? unit(V.cross(axis, v, new V())) : axis;      // along the wider side of the frame
    return { direction: v, up, sun: angle(s, v) <= reach, moon: angle(moon, v) <= reach };
  };
  const both = view(unit(add(add(s, moon), scale(e, 1))), s);     // all three, if they fit
  if (both.sun && both.moon && angle(e, both.direction) <= reach - earthR) return { position, fov, views: [both] };
  const sunView = view(unit(add(e, s)), s);
  const moonView = view(unit(add(e, moon)), moon);
  return { position, fov, views: moonView.moon && angle(e, moonView.direction) <= reach - earthR ? [sunView, moonView] : [sunView] };
}

export async function mount(root, config, body = null) {
  Object.assign(S, { ready: false, error: null, points: 0, created: 0, masked: 0, frames: 0, software: false, renderer: null,
                     phase: "loading", shownAt: null, moonFramed: null, sunFramed: null, sky: null });
  if (!hasWebGL()) { fail(root, "no WebGL"); return; }
  const still = !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  const holder = root.querySelector(".st-fp-canvas");
  const worker = new Worker(config.worker, { type: "module" });
  let widget = null, timer = null, hold = null, stopped = false, frame = 0, last = 0, seq = 0, onPositions = null;
  const stop = () => {
    if (stopped) return;
    stopped = true;
    clearInterval(timer); clearTimeout(hold); cancelAnimationFrame(frame);
    worker.terminate();
    if (widget && !widget.isDestroyed()) widget.destroy();
  };
  const gone = new MutationObserver(() => { if (!root.isConnected) { gone.disconnect(); stop(); } });
  gone.observe(document.body, { childList: true, subtree: true });

  let workerUp = null;
  const up = new Promise((resolve) => { workerUp = resolve; });
  const ready = new Promise((resolve, reject) => {
    worker.onerror = (e) => { workerUp(); reject(new Error(e.message || "worker error")); };
    worker.onmessage = (e) => {
      const d = e.data;
      if (d.type === "up") workerUp();
      else if (d.type === "ready") resolve(d);
      else if (d.type === "error") reject(new Error(d.error || "worker error"));
      else if (d.type === "positions" && d.id === seq && onPositions) onPositions(d.positions[0]);
    };
  });
  const t0 = Date.now();
  // the home globe's own dataset (only the satellites it shows, D-103 note, 20 Dec 2026): its bytes come from the
  // page's early fetch (assets/14_home.js) when there is one, while the worker loads satellite.js
  worker.postMessage({ type: "init", data: config.data, satellite: config.satellite, later: !!body, first: { dates: [t0] } });
  if (body) body.then((b) => worker.postMessage({ type: "body", body: b }, b ? [b] : []));
  const sky = loadSky(config.sky).catch((e) => { S.skyError = String(e); return null; });

  try {
    const base = config.cesium;
    window.CESIUM_BASE_URL = base;
    if (!document.getElementById("sattrack-cesium-css")) {
      document.head.append(Object.assign(document.createElement("link"), { id: "sattrack-cesium-css", rel: "stylesheet", href: `${base}Widgets/CesiumWidget/CesiumWidget.css` }));
    }
    // Cesium's start-up is one long task on the page (1.5 s on a 4x-slowed phone); a module worker can't start while
    // it runs (measured 20 Dec 2026: its script waited ~1.9 s). So the worker is let start first (at most 1 s), and
    // it then reads and propagates the satellites alongside Cesium.
    await Promise.race([up, new Promise((r) => setTimeout(r, 1000))]);
    if (stopped) return;
    const C = await import(`${base}index.js`);
    if (stopped || !root.isConnected) { stop(); return; }
    widget = new C.CesiumWidget(holder, {
      baseLayer: C.ImageryLayer.fromProviderAsync(C.TileMapServiceImageryProvider.fromUrl(C.buildModuleUrl("Assets/Textures/NaturalEarthII"))),
      skyBox: false, creditContainer: document.createElement("div"), shouldAnimate: false, showRenderLoopErrors: false, msaaSamples: 1,
    });
    const scene = widget.scene, camera = scene.camera;
    let lightsReady = Promise.resolve();
    scene.requestRenderMode = true;
    scene.maximumRenderTimeChange = Infinity;
    scene.globe.baseColor = C.Color.fromCssColorString(token("--st-globe-base", "#0c1016"));
    scene.globe.showGroundAtmosphere = false;
    if (scene.skyAtmosphere) scene.skyAtmosphere.show = false;
    const darken = (layer) => Object.assign(layer, EARTH_LOOK);
    for (let i = 0; i < scene.imageryLayers.length; i++) darken(scene.imageryLayers.get(i));
    scene.imageryLayers.layerAdded.addEventListener(darken);
    const when = C.JulianDate.fromDate(new Date());
    widget.clock.currentTime = when;
    scene.globe.enableLighting = true;
    scene.globe.lightingFadeOutDistance = -NIGHT_SHADE * 1e13;
    scene.globe.lightingFadeInDistance = (1 - NIGHT_SHADE) * 1e13;
    S.renderer = (() => { try { const gl = scene.context._gl, ext = gl.getExtension("WEBGL_debug_renderer_info");
      return ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER); } catch (e) { return null; } })();
    if (softwareRenderer(S.renderer)) { S.software = true; widget.resolutionScale = SOFTWARE_RESOLUTION_SCALE; scene.sunBloom = false; }
    try {
      scene.sun = new C.Sun();
      // the Moon in its true place, three times its true size so it can be seen (as on the tracker, owner 12 Dec 2026)
      const r = C.Ellipsoid.MOON.radii;
      scene.moon = new C.Moon({ textureUrl: config.sky + "moon.jpg", onlySunLighting: true, ellipsoid: new C.Ellipsoid(r.x * 3, r.y * 3, r.z * 3) });
      try {
        scene.moon._ellipsoidPrimitive.material = new C.Material({ fabric: {
          uniforms: { image: config.sky + "moon.jpg" },
          source: "czm_material czm_getMaterial(czm_materialInput materialInput) {\n" +
                  "  czm_material material = czm_getDefaultMaterial(materialInput);\n" +
                  "  vec3 c = texture(image, materialInput.st).rgb;\n" +
                  "  material.diffuse = c; material.emission = c * 0.22; material.alpha = 1.0;\n" +
                  "  return material;\n}" } });
      } catch (e) { S.moonError = String(e); }
      scene.moon.show = true;
      scene.postProcessStages.add(new C.PostProcessStage({ name: "sattrack_rim", fragmentShader: RIM_SHADER, uniforms: {
        metresPerPixel: () => 2 * C.Cartesian3.magnitude(camera.positionWC) * Math.tan((camera.frustum.fovy || 1) / 2) / (scene.canvas.clientHeight || 1) } }));
      // City lights on the night side (the wide view looks at the night side). They flashed as the globe turned (owner,
      // 17 Dec 2026): a picture that isn't a power of two is drawn without mipmaps (ImageryLayer.
      // _finalizeReprojectTexture mipmaps power-of-two textures only), and thousands of tiny bright points squeezed
      // onto a globe a few hundred pixels wide sparkle on and off as it moves. The page used to resample the 2700 x
      // 1350 phone picture to 2048 x 1024 on every visit (fetch, resize, re-encode, base64); the picture now ships at
      // that size (vendor/night_lights.py, D-103 note, 20 Dec 2026), so Cesium mipmaps it as it loads.
      const lights = C.ImageryLayer.fromProviderAsync(C.SingleTileImageryProvider.fromUrl(config.lights, { rectangle: C.Rectangle.MAX_VALUE }),
                                                      { dayAlpha: 0, nightAlpha: 1 });
      lightsReady = new Promise((resolve) => {
        lights.readyEvent.addEventListener(() => { S.lights = "2048x1024"; scene.requestRender(); resolve(); });
        lights.errorEvent.addEventListener((e) => { S.lightsError = String(e); resolve(); });
      });
      scene.imageryLayers.add(lights);
      Object.assign(lights, LIGHTS_LOOK);
      lights.brightness = LIGHTS_LOOK.brightness * nightLevel(0.75) / nightLevel(NIGHT_SHADE);
    } catch (e) { S.lookError = String(e); }
    scene.screenSpaceCameraController.enableInputs = false;   // a picture of now that opens the tracker

    // ---- the opening view: the Sun's and Moon's places now, as Cesium draws them
    const M = C.Transforms.computeIcrfToFixedMatrix(when) || C.Transforms.computeTemeToPseudoFixedMatrix(when);
    const toFixed = (p) => C.Matrix3.multiplyByVector(M, p, new C.Cartesian3());
    const sunF = toFixed(C.Simon1994PlanetaryPositions.computeSunPositionInEarthInertialFrame(when));
    const moonF = toFixed(C.Simon1994PlanetaryPositions.computeMoonPositionInEarthInertialFrame(when));
    const unit = (v) => C.Cartesian3.normalize(v, new C.Cartesian3());
    const frameWide = () => (holder.clientWidth || 1) >= (holder.clientHeight || 1);
    // where the page wants the Earth (fractions of the half-width/half-height right of and above the centre): from
    // the page's CSS (--st-fp-earth-x/-y on the globe), beside the hero's text on desktop and above it on a phone; the
    // opening views are planned for the part of the frame the text leaves clear and centred on that spot
    const css = getComputedStyle(root);
    const earthAt = { x: parseFloat(css.getPropertyValue("--st-fp-earth-x")) || 0,
                      y: parseFloat(css.getPropertyValue("--st-fp-earth-y")) || 0 };
    S.earthAt = earthAt;
    const offsetLook = (dir, up, fov, ex, ey) => {
      const V = C.Cartesian3;
      const w = holder.clientWidth || 1, h = holder.clientHeight || 1;
      const tanX = w >= h ? Math.tan(fov / 2) : Math.tan(fov / 2) * w / h;   // Cesium's fov spans the wider side
      const tanY = w >= h ? Math.tan(fov / 2) * h / w : Math.tan(fov / 2);
      const right = V.normalize(V.cross(dir, up, new V()), new V());
      const d = V.normalize(V.subtract(V.subtract(dir, V.multiplyByScalar(right, ex * tanX, new V()), new V()),
                                       V.multiplyByScalar(up, ey * tanY, new V()), new V()), new V());
      const u = V.normalize(V.subtract(up, V.multiplyByScalar(d, V.dot(up, d), new V()), new V()), new V());
      return { direction: d, up: u };
    };
    const plan = revealPlan(C, unit(sunF), unit(moonF), frameWide(), 1 - Math.max(Math.abs(earthAt.x), Math.abs(earthAt.y)));
    // a short, wide hero (540 px, owner's final mock, 22 Dec 2026) puts the turning view further out than the reveal's
    // distance: start further out still (the same directions, the Earth smaller), so the opening always closes in
    {
      const w = holder.clientWidth || 1, h = holder.clientHeight || 1;
      const rEnd = 6.371e6 / Math.sin(Math.atan(END_FIT * Math.tan(VIEW_FOV * DEG / 2) * Math.min(w, h) / Math.max(w, h)));
      if (START_MARGIN * rEnd > REVEAL_DISTANCE) {
        plan.position = C.Cartesian3.multiplyByScalar(plan.position, START_MARGIN * rEnd / REVEAL_DISTANCE, new C.Cartesian3());
      }
    }
    camera.frustum.fov = plan.fov;
    const revealFov = plan.fov / DEG;
    // the opening is north-up (the Sun, near the ecliptic, then lies roughly across the frame), as the whole move is
    const startUp = (v) => {
      const Z = C.Cartesian3.UNIT_Z, d = v.direction;
      return C.Cartesian3.normalize(C.Cartesian3.subtract(Z, C.Cartesian3.multiplyByScalar(d, C.Cartesian3.dot(Z, d), new C.Cartesian3()), new C.Cartesian3()), new C.Cartesian3());
    };
    const look = (v) => camera.setView({ destination: plan.position, orientation: offsetLook(v.direction, startUp(v), plan.fov, earthAt.x, earthAt.y) });
    look(plan.views[0]);
    S.views = plan.views.map((v) => ({ sun: v.sun, moon: v.moon }));
    S.moonFramed = plan.views.some((v) => v.moon);
    S.phiDeg = Math.acos(C.Cartesian3.dot(unit(sunF), unit(moonF))) / DEG;
    // where the Sun and the Moon are on screen (pixels; null off screen or behind): for the browser checks
    S.onScreen = () => {
      const at = (p) => { const w = C.SceneTransforms.worldToWindowCoordinates(scene, p);
        return w && w.x >= 0 && w.y >= 0 && w.x <= scene.canvas.clientWidth && w.y <= scene.canvas.clientHeight ? [Math.round(w.x), Math.round(w.y)] : null; };
      const t = widget.clock.currentTime;
      const m3 = C.Transforms.computeIcrfToFixedMatrix(t) || C.Transforms.computeTemeToPseudoFixedMatrix(t);
      const f = (p) => C.Matrix3.multiplyByVector(m3, p, new C.Cartesian3());
      return { sun: at(f(C.Simon1994PlanetaryPositions.computeSunPositionInEarthInertialFrame(t))),
               moon: at(f(C.Simon1994PlanetaryPositions.computeMoonPositionInEarthInertialFrame(t))),
               earth: at(C.Cartesian3.ZERO), fovDeg: camera.frustum.fov / DEG,
               // the Earth's disc radius on screen, px (its angular radius over the half-lens, scaled to the half-width)
               earthPx: (() => { const cw = scene.canvas.clientWidth, ch = scene.canvas.clientHeight;
                 const half = Math.tan(camera.frustum.fov / 2) * (cw >= ch ? 1 : cw / ch);
                 return Math.round(Math.tan(Math.asin(6.371e6 / C.Cartesian3.magnitude(camera.positionWC))) / half * cw / 2); })() };
    };
    scene.postRender.addEventListener(() => { S.frames++; });

    // ---- the points: every satellite of the home globe's dataset (only those it shows, D-103 note, 20 Dec 2026),
    // made in one pass with their first positions
    const points = scene.primitives.add(new C.PointPrimitiveCollection());
    const colour = C.Color.fromCssColorString(token("--st-payload", "#56B4E9"));
    // two frames first (hidden): Cesium asks for the Earth's imagery and the city lights as it renders, so they download
    // while the dots are made, not after (measured 20 Dec 2026: making 16,000 dots holds a slowed phone ~0.8 s)
    scene.requestRender();
    await new Promise((r) => requestAnimationFrame(() => { scene.requestRender(); requestAnimationFrame(r); }));
    if (stopped) return;
    const first = await ready;
    if (stopped) return;
    // smaller from the wide opening view, so the Earth itself shows among them
    const shrink = new C.NearFarScalar(2.5e7, 1.0, 4.0e7, 0.7);
    // every point alike (owner, 18 Dec 2026: larger dots for stations and system members meant nothing to a visitor),
    // a little smaller on phones (owner, 18 Dec 2026)
    const style = { pixelSize: narrowScreen() ? 1.6 : 2, color: colour.withAlpha(0.45), outlineWidth: 0 };
    const at = new C.Cartesian3();   // reused: a point copies the position it is given
    const firstPositions = first.first.positions[0];
    const drawn = [];   // [index in the dataset, point]
    let shownFirst = 0;
    for (let i = 0; i < first.count; i++) {
      const x = firstPositions[3 * i], ok = !Number.isNaN(x);
      if (ok) shownFirst++;
      drawn.push([i, points.add({ show: ok, scaleByDistance: shrink, ...style,
        position: ok ? C.Cartesian3.fromElements(x * 1000, firstPositions[3 * i + 1] * 1000, firstPositions[3 * i + 2] * 1000, at) : undefined })]);
    }
    S.points = shownFirst;
    const place = (positions) => {
      let shown = 0;
      for (const [i, p] of drawn) {
        const x = positions[3 * i];
        if (Number.isNaN(x) || x === undefined) { p.show = false; continue; }
        p.show = true; shown++;
        p.position = C.Cartesian3.fromElements(x * 1000, positions[3 * i + 1] * 1000, positions[3 * i + 2] * 1000, at);
      }
      S.points = shown;
      scene.requestRender();
    };
    S.created = drawn.length;                                         // points made: one per satellite in the dataset
    S.masked = first.count;                                           // the dataset's count, for the browser checks
    S.outlined = drawn.filter(([, q]) => q.outlineWidth > 0).length;   // 0: no ringed dots
    S.sizes = [...new Set(drawn.map(([, q]) => q.pixelSize))];        // one size: [2], [1.6] on a phone
    onPositions = place;

    // ---- the sky, the city lights and the Earth's first imagery, then show everything at once (owner, 20 Dec 2026:
    // "all at once is still desirable"): one fade, with the dots, the Sun and the Moon already drawn in the hidden
    // frames, so their shaders and buffers are built before anything shows and nothing pops in afterwards
    const loaded = await sky;
    if (stopped) return;
    try {
      if (loaded) { scene.skyBox = new C.SkyBox({ sources: loaded.sources }); S.sky = loaded.folder; }
    } catch (e) { S.skyError = String(e); }
    await Promise.race([lightsReady, new Promise((r) => setTimeout(r, 4000))]);
    if (stopped) return;
    // the globe's first imagery tiles in, and two quiet frames in a row (each under 40 ms), so the opening move starts
    // smoothly; at most 3 s, so a slow tile server never holds the globe back
    await new Promise((resolve) => {
      const until = performance.now() + 3000;
      let prev = performance.now(), calm = 0;
      const tick = (t) => {
        if (stopped) return resolve();
        calm = scene.globe.tilesLoaded && t - prev < 40 ? calm + 1 : 0; prev = t;
        if (calm >= 2 || t > until) resolve(); else { scene.requestRender(); requestAnimationFrame(tick); }
      };
      scene.requestRender();
      requestAnimationFrame(tick);
    });
    if (stopped) return;
    S.ready = true; S.phase = "reveal"; S.shownAt = performance.now();
    // what the one reveal shows (for the browser checks): the dots, the sky and the lights already in
    S.atReveal = { points: S.points, sky: S.sky, lights: S.lights || null, tiles: scene.globe.tilesLoaded };
    S.camera = () => { const p = camera.positionWC, d = camera.directionWC, u = camera.upWC; return [p.x, p.y, p.z, d.x, d.y, d.z, u.x, u.y, u.z]; };
    root.classList.add("is-ready");

    let onScreen = true;
    new IntersectionObserver((es) => { onScreen = es.some((e) => e.isIntersecting); }).observe(root);
    timer = setInterval(() => {
      // not during the opening move: moving 16,000 points stalls a frame (measured 50 to 470 ms on a laptop, owner,
      // 18 Dec 2026: "the zoom isn't smooth"), and a satellite moves ~75 km in the 10 s, too little to see from there
      if (stopped || !onScreen || document.hidden || S.phase === "moving") return;
      seq++;
      worker.postMessage({ type: "compute", id: seq, dates: [Date.now()] });
    }, REFRESH_MS);
    if (still) { S.phase = "still"; return; }

    const turn = (t) => {
      if (stopped) return;
      if (last && onScreen && !document.hidden) { camera.rotate(C.Cartesian3.UNIT_Z, -SPIN * Math.min(t - last, 100)); scene.requestRender(); }
      last = t;
      frame = requestAnimationFrame(turn);
    };
    // ---- one slow move from the first frame to the view over land, blending into the slow turn. The camera travels in
    // longitude, latitude and distance, and its look is kept in its own east-north-up frame, so north stays up the whole
    // way: no roll and no flip. (Blending two separately chosen poses flipped the picture on phones, owner, 18 Dec 2026:
    // the up vector turned 45 degrees in one 100 ms step; a rigid turn about one axis then needed up to 130 degrees of
    // roll to end north-up.)
    const V = C.Cartesian3, M3 = C.Matrix3, ease = (k) => 0.5 - 0.5 * Math.cos(Math.PI * k);   // slow start, slow end
    // The end view: centred on a land-rich, recognisable region, the one whose centre is nearest the Sun's longitude now,
    // so it is the most sunlit (owner, 18 Dec 2026: "the zoom stops on empty sea"). Deterministic from the browser's
    // clock only. Their centres are 85, 95 and 180 degrees apart, so the chosen one is at most 90 degrees from noon
    // (the worst case: noon over the mid-Pacific). The camera already drifts east with the slow turn during the move (SPIN ramping up, on average half
    // of it, so 0.5 x SPIN x the move's length), so it aims that much west of the centre.
    const now = new Date(), hours = now.getUTCHours() + now.getUTCMinutes() / 60;
    const sunLon = ((((12 - hours) * 15) + 540) % 360) - 180;
    const lonGap = (a, b) => Math.abs(((a - b + 540) % 360) - 180);
    const land = LAND_VIEWS.reduce((best, v) => (lonGap(v.lon, sunLon) < lonGap(best.lon, sunLon) ? v : best));
    S.land = land.name;
    const drift = (0.5 * SPIN * MOVE_S * 1000) / DEG;
    const geo0 = C.Cartographic.fromCartesian(plan.position);
    const lon0 = geo0.longitude, lat0 = geo0.latitude;
    let dLon = (land.lon - drift) * DEG - lon0;
    dLon = Math.atan2(Math.sin(dLon), Math.cos(dLon));                                   // the short way round
    const dLat = land.lat * DEG - lat0;
    // the end distance keeps the whole Earth in view with room around it: its disc spans END_FIT of the frame's shorter
    // half-side (owner, 18 Dec 2026: "zoom in less" on a laptop)
    const w = holder.clientWidth || 1, h = holder.clientHeight || 1;
    const tanShort = Math.tan(VIEW_FOV * DEG / 2) * Math.min(w, h) / Math.max(w, h);
    const r0 = V.magnitude(plan.position), r1 = 6.371e6 / Math.sin(Math.atan(END_FIT * tanShort));
    const enu = (lon, lat) => {
      const up = new V(Math.cos(lat) * Math.cos(lon), Math.cos(lat) * Math.sin(lon), Math.sin(lat));
      const east = new V(-Math.sin(lon), Math.cos(lon), 0);
      return { east, north: V.cross(up, east, new V()), up };
    };
    const f0 = enu(lon0, lat0);
    const local = (d) => [V.dot(d, f0.east), V.dot(d, f0.north), V.dot(d, f0.up)];
    const looks = [...plan.views.map((v) => local(v.direction)), [0, 0, -1]];   // the last: straight at the Earth's centre
    const northUp = (d) => V.normalize(V.subtract(V.UNIT_Z, V.multiplyByScalar(d, V.dot(V.UNIT_Z, d), new V()), new V()), new V());
    const start = performance.now();
    let spun = 0, before = start;
    S.phase = "moving";
    const step = () => {
      if (stopped) return;
      const t = performance.now(), u = Math.min(1, (t - start) / (MOVE_S * 1000));
      const k = ease(u);
      // the slow turn starts with the move and builds up as the move settles, so there is no stop at the handover
      // (owner, 18 Dec 2026: "zoom briefly pauses after zoom in")
      spun += SPIN * (u * u * (3 - 2 * u)) * Math.min(t - before, 100);
      before = t;
      const lon = lon0 + dLon * k + spun, lat = lat0 + dLat * k, r = r0 + (r1 - r0) * k;
      const f = enu(lon, lat);
      const span = k * (looks.length - 1), i = Math.min(looks.length - 2, Math.floor(span)), g = span - i;
      const L = looks[i].map((x, n) => x + (looks[i + 1][n] - x) * g);
      const dir = V.normalize(V.add(V.add(V.multiplyByScalar(f.east, L[0], new V()), V.multiplyByScalar(f.north, L[1], new V()), new V()),
                                    V.multiplyByScalar(f.up, L[2], new V()), new V()), new V());
      const fov = (revealFov + (VIEW_FOV - revealFov) * k) * DEG;
      camera.frustum.fov = fov;
      // the view's centre sits where the page wants the Earth (beside the hero's text): the look turns away from it
      // by the angle that puts it there on screen
      camera.setView({ destination: V.multiplyByScalar(f.up, r, new V()), orientation: offsetLook(dir, northUp(dir), fov, earthAt.x, earthAt.y) });
      scene.requestRender();
      if (u < 1) frame = requestAnimationFrame(step);
      else { camera.frustum.fov = VIEW_FOV * DEG; S.phase = "turning"; last = performance.now(); frame = requestAnimationFrame(turn); }
    };
    frame = requestAnimationFrame(step);
  } catch (e) {
    stop();
    fail(root, e);
  }
}
