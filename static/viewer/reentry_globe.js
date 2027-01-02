// The globe on Events > Re-entered objects: the tracker's Earth (the self-hosted Cesium, same imagery, dimming, day and
// night, sky and soft rim) with a mark for every object that has a recorded place (owner, 13 Dec 2026; arranged as round 6, D-138).
//
// - It opens over the visitor's place and turns slowly until touched; wheel, drag and pinch work as on the tracker; north
//   stays up, with no tilt limit short of the poles, so a polar mark can be centred.
// - Tools top right: turn or pause, zoom in, zoom out, reset. A press on a mark selects it, with every mark at that spot.
// - static/viewer/reentries.js owns everything else: the filters, the key, the card under the globe and the list.
// Every data string is written with textContent or as a canvas label.
import { placeNow, grantedPlace } from "./home_place.js";
import { addSeaIce } from "./globe_look.js";

const EARTH_LOOK = { brightness: 0.55, contrast: 1.2, saturation: 0.8, gamma: 1.1 };
const NIGHT_SHADE = 0.9;
const SKY_URL = "/static/sky/";
const MARK_KM = 30;          // the marks float this far above the ground, so the Earth never cuts into them
const NAMES = 24;            // the most names shown at once, zoomed right in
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
const h = (tag, attrs = {}, ...kids) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") e.className = v; else if (k === "text") e.textContent = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v); else e.setAttribute(k, v === true ? "" : v);
  }
  for (const c of kids) e.append(c);
  return e;
};
const ICONS = {
  up: '<path d="M6 15l6-6 6 6"/>', down: '<path d="M6 9l6 6 6-6"/>',
  pause: '<path d="M8 5v14M16 5v14"/>', play: '<path d="M7 5l12 7-12 7z"/>', plus: '<path d="M12 5v14M5 12h14"/>', minus: '<path d="M5 12h14"/>',
  home: '<path d="M3 11l9-7 9 7v9h-6v-6H9v6H3z"/>',
};
const icon = (k) => { const s = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  s.setAttribute("class", "x-rx-ico"); s.setAttribute("viewBox", "0 0 24 24"); s.setAttribute("aria-hidden", "true");
  s.innerHTML = ICONS[k]; return s; };   // fixed strings above, never data
function hasWebGL() {
  try { const c = document.createElement("canvas"); return !!(c.getContext("webgl2") || c.getContext("webgl")); } catch (e) { return false; }
}

const S0 = window.sattrackReentryGlobe = { ready: false, error: null, marks: 0, shown: 0, selected: null };

/* box: where to draw. base: Cesium's address. colour(r), alpha(r): a mark's look. onSelect(r, here): a mark was pressed; here: every
   object marked at that spot. Records need key, name, lon, lat, unsure and date. Returns { show(records), select(r, fly), recolour(),
   stopSpin() }, which work before the globe is ready and without WebGL. */
export function createGlobe(box, { base, colour, alpha, onSelect }) {
  const reduced = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
  const gl = h("div", { class: "x-rx-gl", role: "group", tabindex: "0", "aria-label": "Globe of re-entry places. Drag to turn it, scroll or pinch to zoom. The list below shows the same objects." });
  const gwait = h("div", { class: "x-rx-gwait", text: "Loading the globe…" });
  const selLab = h("div", { class: "x-rx-sellab", "aria-hidden": "true", hidden: true });
  const spinBtn = h("button", { type: "button" });
  const tools = h("div", { class: "x-rx-gov x-rx-gtl", role: "group", "aria-label": "Globe tools" }, spinBtn,
    h("button", { type: "button", "aria-label": "Zoom in", title: "Zoom in", onclick: () => api.zoomBy && api.zoomBy(1) }, icon("plus")),
    h("button", { type: "button", "aria-label": "Zoom out", title: "Zoom out", onclick: () => api.zoomBy && api.zoomBy(-1) }, icon("minus")),
    h("button", { type: "button", "aria-label": "Reset view", title: "Reset view", onclick: () => api.goHome && api.goHome(0.8) }, icon("home")));
  box.append(gl, selLab, gwait, tools);
  const api = { records: [], sel: null, spin: !reduced(),
    show(records) { api.records = records; S0.shown = records.length; if (api.build) api.build(); },
    select(r, fly) { api.sel = r; S0.selected = r ? r.name : null; if (api.mark) api.mark(r, fly); else api.flyTo = fly ? r : null; },
    recolour() { if (api.apply) api.apply(); },
    stopSpin() { if (api.spin) { api.spin = false; spinUI(); } } };
  const spinUI = () => { spinBtn.setAttribute("aria-pressed", String(api.spin)); spinBtn.replaceChildren(icon(api.spin ? "pause" : "play"));
    spinBtn.title = api.spin ? "Pause the turning globe" : "Turn the globe slowly"; spinBtn.setAttribute("aria-label", api.spin ? "Pause" : "Turn"); };
  spinUI();
  spinBtn.addEventListener("click", () => { api.spin = !api.spin; spinUI(); });
  if (!hasWebGL()) {
    gwait.textContent = "This browser can't draw the globe (it needs WebGL). The list below has the same objects."; S0.error = "no WebGL"; tools.hidden = true;
    return api;
  }
  start().catch((e) => { S0.error = String(e); gwait.textContent = "The globe could not load. The list below has the same objects."; gwait.hidden = false; tools.hidden = true; });
  return api;

  async function start() {
    if (!base) throw new Error("no Cesium address");
    window.CESIUM_BASE_URL = base;
    if (!document.getElementById("sattrack-cesium-css")) {
      document.head.append(Object.assign(document.createElement("link"), { id: "sattrack-cesium-css", rel: "stylesheet", href: `${base}Widgets/CesiumWidget/CesiumWidget.css` }));
    }
    const C = await import(`${base}index.js`);
    if (!box.isConnected) return;
    const widget = new C.CesiumWidget(gl, {
      baseLayer: C.ImageryLayer.fromProviderAsync(C.TileMapServiceImageryProvider.fromUrl(C.buildModuleUrl("Assets/Textures/NaturalEarthII"))),
      skyBox: false, creditContainer: document.createElement("div"), shouldAnimate: false, showRenderLoopErrors: false, msaaSamples: 1,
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
    try { addSeaIce(C, scene, () => { S0.iceReady = true; }, (e) => { S0.iceError = String(e); }); } catch (e) { S0.iceError = String(e); }
    try {
      const small = Math.min(window.innerWidth || Infinity, (window.screen && window.screen.width) || Infinity) < 768;
      const face = (f) => `${SKY_URL}${small ? "nasa-1k" : "nasa-2k"}/${f}.jpg`;
      scene.skyBox = new C.SkyBox({ sources: { positiveX: face("px"), negativeX: face("mx"), positiveY: face("py"), negativeY: face("my"), positiveZ: face("pz"), negativeZ: face("mz") } });
      scene.sun = new C.Sun();
      scene.postProcessStages.add(new C.PostProcessStage({ name: "sattrack_rim", fragmentShader: RIM_SHADER, uniforms: {
        metresPerPixel: () => 2 * C.Cartesian3.magnitude(camera.positionWC) * Math.tan((camera.frustum.fovy || 1) / 2) / (scene.canvas.clientHeight || 1) } }));
    } catch (e) { S0.lookError = String(e); }
    // as on the tracker: drag turns, the wheel and a pinch zoom; north stays up (no tilt, no look)
    const ctl = scene.screenSpaceCameraController;
    ctl.enableTilt = false; ctl.enableLook = false; ctl.enableTranslate = false;
    ctl.minimumZoomDistance = 4e5; ctl.maximumZoomDistance = 6e7;

    // ---- the marks: one small point a place, oldest drawn first so the newest sit on top; names from a small pool
    const points = scene.primitives.add(new C.PointPrimitiveCollection());
    const labels = scene.primitives.add(new C.LabelCollection());
    const pool = Array.from({ length: NAMES }, () => labels.add({ show: false, font: "600 11px 'IBM Plex Sans', system-ui, sans-serif",
      fillColor: C.Color.fromCssColorString("#eef2f6"), showBackground: true, backgroundColor: C.Color.fromCssColorString("rgba(11,14,19,0.8)"),
      backgroundPadding: new C.Cartesian2(5, 3), horizontalOrigin: C.HorizontalOrigin.LEFT, verticalOrigin: C.VerticalOrigin.CENTER,
      disableDepthTestDistance: Number.POSITIVE_INFINITY }));
    const dark = C.Color.fromCssColorString("#05070c"), css = new Map();
    const paint = (c) => { if (!css.has(c)) css.set(c, C.Color.fromCssColorString(c)); return css.get(c); };
    const P = new Map();
    const styleMark = (m) => {
      const r = m.r, col = paint(colour(r)), a = alpha(r);
      if (api.sel === r) { m.pt.pixelSize = 13; m.pt.color = col; m.pt.outlineColor = C.Color.WHITE; m.pt.outlineWidth = 2.5; return; }
      m.pt.pixelSize = 7;
      if (r.unsure) { m.pt.color = col.withAlpha(0.06); m.pt.outlineColor = col.withAlpha(a); m.pt.outlineWidth = 1.6; }
      else { m.pt.color = col.withAlpha(a); m.pt.outlineColor = dark.withAlpha(0.25 + 0.4 * a); m.pt.outlineWidth = 0.8; }
    };
    api.apply = () => { for (const m of P.values()) styleMark(m); api.labelsDirty = true; scene.requestRender(); };
    api.build = () => {
      points.removeAll(); P.clear();
      for (const r of api.records.slice().sort((a, b) => a.date < b.date ? -1 : a.date > b.date ? 1 : 0)) {
        const pos = C.Cartesian3.fromDegrees(r.lon, r.lat, MARK_KM * 1000);
        P.set(r.key, { r, pt: points.add({ position: pos, id: r.key }), pos, w: Math.ceil(r.name.length * 6.1) + 10 });
      }
      S0.marks = P.size;
      api.apply();
    };

    // ---- names: the selected place, then the newest; more as you zoom in; never overlapping (screen-space check)
    const winPos = (pos) => C.SceneTransforms.worldToWindowCoordinates(scene, pos);
    const facing = (pos) => C.Cartesian3.dot(pos, camera.positionWC) / C.Cartesian3.magnitude(pos) > 6371000 + 0.02 * C.Cartesian3.magnitude(camera.positionWC);
    function placeLabels() {
      api.labelsDirty = false; api.selM = null;
      const W = gl.clientWidth, H = gl.clientHeight, zk = farNow() / dist();   // 1 at the opening view
      const a = tools.getBoundingClientRect(), g = gl.getBoundingClientRect();
      const boxes = [{ x0: a.left - g.left - 4, y0: a.top - g.top - 4, x1: a.right - g.left + 4, y1: a.bottom - g.top + 4 }];
      const fits = (b) => b.x0 >= 2 && b.y0 >= 2 && b.x1 <= W - 2 && b.y1 <= H - 2 && !boxes.some((o) => b.x0 < o.x1 && b.x1 > o.x0 && b.y0 < o.y1 && b.y1 > o.y0);
      const most = zk < 1.5 ? 4 : zk < 3 ? 10 : NAMES, cand = [];
      for (const m of P.values()) { if (!facing(m.pos)) continue; const p = winPos(m.pos); if (p && p.x > -10 && p.y > -10 && p.x < W + 10 && p.y < H + 10) cand.push({ m, p }); }
      cand.sort((x, y) => (y.m.r === api.sel) - (x.m.r === api.sel) || (y.m.r.date > x.m.r.date ? 1 : y.m.r.date < x.m.r.date ? -1 : 0));
      let n = 0, used = 0; const seen = new Set();
      for (const { m, p } of cand) {
        const sel = m.r === api.sel;
        if (used >= most && !sel) break;
        const spot = Math.round(p.x / 4) + "," + Math.round(p.y / 4); if (seen.has(spot) && !sel) continue; seen.add(spot);
        if (sel && selLab.textContent !== m.r.name) selLab.textContent = m.r.name;
        const w = sel ? (selLab.hidden = false, selLab.offsetWidth) : m.w, hh = sel ? Math.ceil(selLab.offsetHeight / 2) : 9, gap = sel ? 13 : 10;
        const at = [[gap, 0], [-gap - w, 0], [-w / 2, -16 - hh + 9], [-w / 2, 16 + hh - 9]].map(([ox, oy]) => ({ ox, oy, x0: p.x + ox, y0: p.y + oy - hh, x1: p.x + ox + w, y1: p.y + oy + hh }));
        const b = at.find(fits) || (sel ? at[0] : null);
        if (!b) continue;
        boxes.push(b); n += 1;
        if (sel) { api.selM = m; api.selOff = [b.ox, b.oy - hh]; }
        else { const lb = pool[used]; used += 1; lb.position = m.pos; lb.text = m.r.name; lb.show = true; lb.pixelOffset = new C.Cartesian2(b.ox + 5, b.oy); }
      }
      for (let i = used; i < NAMES; i++) pool[i].show = false;
      S0.labels = n; S0.visible = cand.length;
      placeSel();
    }
    // every frame: the selected name rides on its mark (the canvas names are re-placed only after the view settles)
    function placeSel() {
      const m = api.selM, p = m && api.sel === m.r && facing(m.pos) ? winPos(m.pos) : null;
      if (!p) { if (!selLab.hidden) selLab.hidden = true; return; }
      selLab.hidden = false;
      selLab.style.transform = `translate(${Math.round(p.x + api.selOff[0])}px, ${Math.round(p.y + api.selOff[1])}px)`;
    }

    // ---- the view: north up, looking straight down; a known place for the opening view (home_place.js)
    const farNow = () => {
      const w = scene.canvas.clientWidth || 1, hh = scene.canvas.clientHeight || 1;
      const half = Math.atan(Math.tan(Math.PI / 6) * Math.min(w, hh) / Math.max(w, hh));
      return 6378137 / Math.sin(Math.atan(0.8 * Math.tan(half)));
    };
    const dist = () => C.Cartesian3.magnitude(camera.positionWC);
    const viewOver = (lon, lat, distance, heading) => ({ destination: C.Cartesian3.multiplyByScalar(C.Cartesian3.normalize(C.Cartesian3.fromDegrees(lon, lat), new C.Cartesian3()), distance, new C.Cartesian3()),
      orientation: { heading: heading || 0, pitch: -Math.PI / 2, roll: 0 } });
    const lookAt = (lon, lat, seconds, distance, heading) => { camera.cancelFlight(); const v = viewOver(lon, lat, distance || farNow(), heading);
      if (!seconds || reduced()) { camera.setView(v); scene.requestRender(); api.labelsDirty = true; } else camera.flyTo({ ...v, duration: seconds, complete: () => { api.labelsDirty = true; scene.requestRender(); } }); };
    let homeAt = placeNow(), touched = false;
    api.goHome = (s) => lookAt(homeAt ? homeAt.lon : 20, homeAt && Number.isFinite(homeAt.lat) ? homeAt.lat : 15, s);
    api.goHome(0);
    grantedPlace().then((p) => { if (!p || widget.isDestroyed()) return; if (!homeAt || homeAt.source !== "saved") { homeAt = p; if (!touched) api.goHome(0); } });
    api.zoomBy = (d) => { const hgt = Math.max(camera.positionCartographic.height, 1000); if (d > 0) camera.zoomIn(hgt * 0.4); else camera.zoomOut(hgt * 0.4 / 0.6); api.labelsDirty = true; scene.requestRender(); };

    api.mark = (r, fly) => {
      api.apply();
      if (r && fly && P.has(r.key)) { api.stopSpin(); touched = true; lookAt(r.lon, r.lat, 0.8, Math.min(dist(), farNow() * 0.75)); }
    };

    // ---- picking: a click or tap on a mark selects it, with every mark at the same spot
    const handler = new C.ScreenSpaceEventHandler(scene.canvas);
    const pickAt = (pos) => { const hit = scene.drillPick(pos, 6, 9, 9).find((o) => o && o.collection === points && P.has(o.id)); return hit ? P.get(hit.id) : null; };
    handler.setInputAction((c) => {
      const m = pickAt(c.position), p0 = m && winPos(m.pos);
      if (!p0) return;
      const here = [...P.values()].filter((o) => { if (!facing(o.pos)) return false; const p = winPos(o.pos); return p && Math.hypot(p.x - p0.x, p.y - p0.y) <= 3; }).map((o) => o.r);
      if (!here.includes(m.r)) here.push(m.r);
      here.sort((a, b) => b.date > a.date ? 1 : b.date < a.date ? -1 : 0);
      api.stopSpin(); touched = true;
      onSelect(here[0], here);
    }, C.ScreenSpaceEventType.LEFT_CLICK);
    let hoverT = 0;
    handler.setInputAction((mv) => { if (hoverT) return; hoverT = setTimeout(() => { hoverT = 0; if (widget.isDestroyed()) return;
      scene.canvas.style.cursor = pickAt(mv.endPosition) ? "pointer" : ""; }, 80); }, C.ScreenSpaceEventType.MOUSE_MOVE);
    const touch = () => { touched = true; api.stopSpin(); };
    scene.canvas.addEventListener("pointerdown", touch);
    scene.canvas.addEventListener("wheel", touch, { passive: true });

    // ---- the loop: the slow turn (4 degrees a second), and the names after the view moves
    let last = performance.now(), lastCam = null, lastLab = 0;
    const camKey = () => { const p = camera.positionWC, d = camera.directionWC; return `${p.x.toFixed(0)},${p.y.toFixed(0)},${p.z.toFixed(0)},${d.x.toFixed(4)},${d.y.toFixed(4)}`; };
    const loop = (t) => {
      if (widget.isDestroyed()) return;
      const dt = Math.min(100, t - last); last = t;
      if (api.spin && box.isConnected && !document.hidden) { camera.rotate(C.Cartesian3.UNIT_Z, -dt * 0.004 * Math.PI / 180); scene.requestRender(); }
      const k = camKey();
      if ((k !== lastCam && t - lastLab > 180) || api.labelsDirty) { lastCam = k; lastLab = t; placeLabels(); scene.requestRender(); }
      else if (api.selM || !selLab.hidden) placeSel();
      requestAnimationFrame(loop);
    };
    api.build();
    if (api.flyTo) api.mark(api.flyTo, true);
    requestAnimationFrame(loop);
    gwait.hidden = true;
    [300, 1000, 2500, 5000, 9000].forEach((ms) => setTimeout(() => { if (!widget.isDestroyed()) { api.labelsDirty = true; scene.requestRender(); } }, ms));
    const gone = setInterval(() => {
      if (box.isConnected) return;
      clearInterval(gone);
      if (!handler.isDestroyed()) handler.destroy();
      if (!widget.isDestroyed()) widget.destroy();
      S0.ready = false;
    }, 1000);
    Object.assign(S0, { ready: true, scene,
      screenOf: (key) => { const m = P.get(key); if (!m || !facing(m.pos)) return null; const w = winPos(m.pos), b = scene.canvas.getBoundingClientRect(); return w ? { x: b.x + w.x, y: b.y + w.y } : null; },
      cameraLonLat: () => { const c = camera.positionCartographic; return { lon: C.Math.toDegrees(c.longitude), lat: C.Math.toDegrees(c.latitude), height: c.height }; },
      spinning: () => api.spin });
  }
}
