// The home page's live globe (front-page refresh, the owner's pick B · Balanced, split hero L1; 17 Dec 2026).
//
// The tracker's Earth (the same imagery, night shade, sky, Sun and rim glow as the re-entry globe and the tracker,
// D-090) with the objects the tracker opens with, where they are now: the tracker's own worker (worker.js) works the
// positions out from the same objects dataset and the same starting filters, so the two pages agree. The globe takes
// no input (no wheel, drag or pinch: it never traps the page's scrolling) and has no controls on it; the link around
// it opens the tracker. It turns slowly unless the visitor asks for reduced motion, refreshes the positions every few
// seconds while it is on screen and the tab is visible, and stops (worker ended, Cesium destroyed) once the page goes.
//
// After PR #185 merges, the Earth's look can come from its shared globe_look.js instead of the copy below.
import { softwareRenderer } from "./viewer.js";

const EARTH_LOOK = { brightness: 0.55, contrast: 1.2, saturation: 0.8, gamma: 1.1 };
const NIGHT_SHADE = 0.9;
const SKY_URL = "/static/sky/";
const SOFTWARE_RESOLUTION_SCALE = 0.74;   // as on the tracker (D-090)
const REFRESH_MS = 2000;                   // positions every 2 s; a satellite in low orbit moves ~15 km in that time
const SPIN = 0.00006;                      // radians per frame-ms ÷ 1000: about one turn every 3 minutes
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
const S = window.sattrackHomeGlobe = { ready: false, error: null, points: 0, frames: 0, software: false, renderer: null };

function hasWebGL() {
  try { const c = document.createElement("canvas"); return !!(c.getContext("webgl2") || c.getContext("webgl")); } catch (e) { return false; }
}

function fail(root, error) {
  S.error = String(error);
  const msg = root.querySelector(".st-fp-globe-msg");
  if (msg) msg.hidden = false;
  root.classList.add("is-off");
}

export async function mount(root, config) {
  Object.assign(S, { ready: false, error: null, points: 0, frames: 0 });   // a fresh globe each time the page opens
  if (!hasWebGL()) { fail(root, "no WebGL"); return; }
  const holder = root.querySelector(".st-fp-canvas");
  const worker = new Worker(config.worker, { type: "module" });
  let widget = null, timer = null, stopped = false, frame = 0, last = 0, seq = 0;
  const stop = () => {
    if (stopped) return;
    stopped = true;
    clearInterval(timer); cancelAnimationFrame(frame);
    worker.terminate();
    if (widget && !widget.isDestroyed()) widget.destroy();
  };
  // the page goes (Dash swaps page-content): stop everything
  const gone = new MutationObserver(() => { if (!root.isConnected) { gone.disconnect(); stop(); } });
  gone.observe(document.body, { childList: true, subtree: true });

  const ready = new Promise((resolve, reject) => {
    worker.onerror = (e) => reject(new Error(e.message || "worker error"));
    worker.onmessage = (e) => {
      const d = e.data;
      if (d.type === "ready") resolve(d);
      else if (d.type === "error") reject(new Error(d.error || "worker error"));
      else if (d.type === "positions" && d.id === seq && onPositions) onPositions(d.positions[0]);
    };
  });
  let onPositions = null;
  const t0 = Date.now();
  worker.postMessage({ type: "init", data: config.data, satellite: config.satellite, filterSpec: config.filterSpec,
                       rules: config.specRules, spec: config.spec, first: { dates: [t0] } });

  try {
    const base = config.cesium;
    window.CESIUM_BASE_URL = base;
    if (!document.getElementById("sattrack-cesium-css")) {
      document.head.append(Object.assign(document.createElement("link"), { id: "sattrack-cesium-css", rel: "stylesheet", href: `${base}Widgets/CesiumWidget/CesiumWidget.css` }));
    }
    const C = await import(`${base}index.js`);
    if (stopped || !root.isConnected) { stop(); return; }
    widget = new C.CesiumWidget(holder, {
      baseLayer: C.ImageryLayer.fromProviderAsync(C.TileMapServiceImageryProvider.fromUrl(C.buildModuleUrl("Assets/Textures/NaturalEarthII"))),
      skyBox: false, creditContainer: document.createElement("div"), shouldAnimate: false, showRenderLoopErrors: false, msaaSamples: 1,
      useBrowserRecommendedResolution: true,
    });
    const scene = widget.scene, camera = scene.camera;
    scene.requestRenderMode = true;
    scene.maximumRenderTimeChange = Infinity;
    scene.globe.baseColor = C.Color.fromCssColorString(token("--st-globe-base", "#0c1016"));
    scene.globe.showGroundAtmosphere = false;
    if (scene.skyAtmosphere) scene.skyAtmosphere.show = false;
    const darken = (layer) => Object.assign(layer, EARTH_LOOK);
    for (let i = 0; i < scene.imageryLayers.length; i++) darken(scene.imageryLayers.get(i));
    scene.imageryLayers.layerAdded.addEventListener(darken);
    widget.clock.currentTime = C.JulianDate.fromDate(new Date());
    scene.globe.enableLighting = true;
    scene.globe.lightingFadeOutDistance = -NIGHT_SHADE * 1e13;
    scene.globe.lightingFadeInDistance = (1 - NIGHT_SHADE) * 1e13;
    try {
      const small = Math.min(window.innerWidth || Infinity, (window.screen && window.screen.width) || Infinity) < 768;
      const face = (f) => `${SKY_URL}${small ? "nasa-1k" : "nasa-2k"}/${f}.jpg`;
      scene.skyBox = new C.SkyBox({ sources: { positiveX: face("px"), negativeX: face("mx"), positiveY: face("py"), negativeY: face("my"), positiveZ: face("pz"), negativeZ: face("mz") } });
      scene.sun = new C.Sun();
      scene.postProcessStages.add(new C.PostProcessStage({ name: "sattrack_rim", fragmentShader: RIM_SHADER, uniforms: {
        metresPerPixel: () => 2 * C.Cartesian3.magnitude(camera.positionWC) * Math.tan((camera.frustum.fovy || 1) / 2) / (scene.canvas.clientHeight || 1) } }));
    } catch (e) { S.lookError = String(e); }
    S.renderer = (() => { try { const gl = scene.context._gl, ext = gl.getExtension("WEBGL_debug_renderer_info");
      return ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER); } catch (e) { return null; } })();
    if (softwareRenderer(S.renderer)) { S.software = true; widget.resolutionScale = SOFTWARE_RESOLUTION_SCALE; scene.sunBloom = false; }
    // no input at all: the globe is a picture of now that opens the tracker
    const ctl = scene.screenSpaceCameraController;
    ctl.enableInputs = false;
    // the opening view: over the sunlit side (the longitude under the Sun now, so the Earth is lit, not night),
    // far enough out to see the whole Earth with the ring of geostationary satellites at the edges
    const now = new Date(), hours = now.getUTCHours() + now.getUTCMinutes() / 60;
    const sunLon = ((((12 - hours) * 15) + 540) % 360) - 180;
    camera.setView({ destination: C.Cartesian3.fromDegrees(sunLon - 25, 15, 2.0e7) });
    scene.postRender.addEventListener(() => { S.frames++; });

    const points = scene.primitives.add(new C.PointPrimitiveCollection());
    const colour = C.Color.fromCssColorString(token("--st-payload", "#56B4E9"));
    const edge = C.Color.fromCssColorString("#05070c").withAlpha(0.5);
    const place = (positions) => {
      const n = positions.length / 3;
      while (points.length < n) points.add({ pixelSize: 2.5, color: colour.withAlpha(0.85), outlineColor: edge, outlineWidth: 0 });
      let shown = 0;
      for (let i = 0; i < n; i++) {
        const p = points.get(i), x = positions[3 * i];
        if (Number.isNaN(x)) { p.show = false; continue; }
        p.show = true; shown++;
        p.position = new C.Cartesian3(x * 1000, positions[3 * i + 1] * 1000, positions[3 * i + 2] * 1000);
      }
      S.points = shown;
      scene.requestRender();
    };
    onPositions = place;

    const first = await ready;
    if (stopped) return;
    place(first.first.positions[0]);
    S.ready = true;
    root.classList.add("is-ready");

    // refresh while on screen and the tab is visible; turn slowly unless reduced motion is asked for
    let onScreen = true;
    new IntersectionObserver((es) => { onScreen = es.some((e) => e.isIntersecting); }).observe(root);
    timer = setInterval(() => {
      if (stopped || !onScreen || document.hidden) return;
      seq++;
      worker.postMessage({ type: "compute", id: seq, dates: [Date.now()] });
    }, REFRESH_MS);
    const still = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (!still) {
      const turn = (t) => {
        if (stopped) return;
        if (last && onScreen && !document.hidden) { camera.rotate(C.Cartesian3.UNIT_Z, -SPIN * Math.min(t - last, 100)); scene.requestRender(); }
        last = t;
        frame = requestAnimationFrame(turn);
      };
      frame = requestAnimationFrame(turn);
    }
  } catch (e) {
    stop();
    fail(root, e);
  }
}
