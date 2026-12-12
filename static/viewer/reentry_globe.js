// PREVIEW ONLY (look refresh round 5; owner, 12 Dec 2026: "covert the map to a globe that someone can rotate like the
// tracker to see where objected have fallen (maybe with some kind of filter)"). The globe at the top of Events >
// Re-entered objects: one mark for each object whose place GCAT records, on the tracker's Earth (same imagery and
// dimming, day and night, sky, soft rim). A first mock for discussion.
//
// - Loaded on demand by assets/09_explore.js, only when the page has div.x-rx-globe (drawn only in the design preview,
//   app/core/explore_reentries.py). It uses the same self-hosted Cesium as the tracker (data-cesium on the element).
// - The marks are read from the list's own rows (data-lon, data-lat, data-u, data-k, data-n ...), so the globe and the
//   list can never disagree. The list's filters (type, period, how) set data-m on each row and send "x-rx-filtered"
//   on the group; the marks follow. Nothing is fetched but Cesium, its imagery and the sky.
// - Controls are outside the Earth: zoom and Reset view in the panel's head, the filters in the page's bar. The mouse
//   wheel is left to the page (it scrolls), so zoom is the buttons, a pinch or a right-drag.
// - A click or tap on a mark selects it: its line under the globe, with "Show in the list". A place in the list is a
//   button that turns the globe to its mark.
// - The look's values repeat static/viewer/viewer.js (EARTH_LOOK, the night shade, the sky set, RIM_SHADER); a
//   production version would share them in one module.
// Every data string is written with textContent.
import { placeNow, grantedPlace } from "./home_place.js";

const EARTH_LOOK = { brightness: 0.55, contrast: 1.2, saturation: 0.8, gamma: 1.1 };
const NIGHT_SHADE = 0.9;
const SKY_URL = "/static/sky-preview/";
const TYPE = { p: ["--st-payload", "#56b4e9", "Payload"], r: ["--st-rocket", "#e69f00", "Rocket body"], d: ["--st-debris", "#cc79a7", "Debris"] };
const MARK_KM = 30;          // the marks float this far above the ground, so the Earth never cuts into them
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
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text; return e; };
const S = window.sattrackReentryGlobe = { ready: false, error: null, marks: 0, shown: 0, selected: null };

function hasWebGL() {
  try { const c = document.createElement("canvas"); return !!(c.getContext("webgl2") || c.getContext("webgl")); } catch (e) { return false; }
}

export async function mount(box) {
  const group = box.closest(".x-rx-list");
  const wait = box.querySelector(".x-rx-gwait");
  const say = (text) => { if (wait) { wait.textContent = text; wait.hidden = false; } };
  if (!group) return;
  if (!hasWebGL()) { say("This browser can't draw the globe (it needs WebGL). The list below has the same objects."); S.error = "no WebGL"; return; }
  const base = box.dataset.cesium;
  window.CESIUM_BASE_URL = base;
  if (!document.getElementById("sattrack-cesium-css")) {
    document.head.append(Object.assign(document.createElement("link"), { id: "sattrack-cesium-css", rel: "stylesheet",
      href: `${base}Widgets/CesiumWidget/CesiumWidget.css` }));
  }
  const C = await import(`${base}index.js`);
  if (!box.isConnected) return;
  const widget = new C.CesiumWidget(box, {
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
  // day and night as they are now, shaded as on the tracker
  widget.clock.currentTime = C.JulianDate.fromDate(new Date());
  scene.globe.enableLighting = true;
  scene.globe.lightingFadeOutDistance = -NIGHT_SHADE * 1e13;
  scene.globe.lightingFadeInDistance = (1 - NIGHT_SHADE) * 1e13;
  try {
    const narrow = Math.min(window.innerWidth || Infinity, (window.screen && window.screen.width) || Infinity) < 768;
    const face = (f) => `${SKY_URL}${narrow ? "nasa-crisp-1k-r5" : "nasa-crisp-2k-r5"}/${f}.jpg`;
    scene.skyBox = new C.SkyBox({ sources: { positiveX: face("px"), negativeX: face("mx"), positiveY: face("py"), negativeY: face("my"),
                                             positiveZ: face("pz"), negativeZ: face("mz") } });
    scene.sun = new C.Sun();
    scene.postProcessStages.add(new C.PostProcessStage({ name: "sattrack_rim", fragmentShader: RIM_SHADER, uniforms: {
      metresPerPixel: () => 2 * C.Cartesian3.magnitude(camera.positionWC) * Math.tan((camera.frustum.fovy || 1) / 2) / (scene.canvas.clientHeight || 1) } }));
  } catch (e) { S.lookError = String(e); }
  // turning and zooming only: north stays up, the wheel scrolls the page
  const ctl = scene.screenSpaceCameraController;
  ctl.enableTilt = false; ctl.enableLook = false; ctl.enableTranslate = false;
  ctl.zoomEventTypes = [C.CameraEventType.PINCH, C.CameraEventType.RIGHT_DRAG];
  ctl.minimumZoomDistance = 1.2e6; ctl.maximumZoomDistance = 6e7;
  // Cesium takes the wheel for itself even when it does not zoom with it: stop the wheel reaching it, so the page scrolls
  box.addEventListener("wheel", (e) => e.stopPropagation(), { capture: true, passive: true });

  // ---- the marks, from the list's rows
  const rows = Array.from(group.querySelectorAll("tr.x-rx-row[data-lon]"));
  const points = scene.primitives.add(new C.PointPrimitiveCollection());
  const dark = C.Color.fromCssColorString(token("--st-bg", "#05070c"));
  const marks = rows.map((row, i) => {
    const k = TYPE[row.dataset.k] ? row.dataset.k : "d", colour = C.Color.fromCssColorString(token(TYPE[k][0], TYPE[k][1]));
    const unsure = row.dataset.u === "1";
    const point = points.add({
      position: C.Cartesian3.fromDegrees(Number(row.dataset.lon), Number(row.dataset.lat), MARK_KM * 1000), id: i,
      pixelSize: unsure ? 7 : 8, color: unsure ? colour.withAlpha(0.12) : colour.withAlpha(0.92),
      outlineColor: unsure ? colour : dark, outlineWidth: unsure ? 2 : 1 });
    return { row, point, k, colour, unsure, size: unsure ? 7 : 8 };
  });
  S.marks = marks.length;

  // ---- the opening view: the visitor's part of the world when the browser already knows it (home_place.js)
  // far enough back for the whole Earth to fill about 80% of the view's shorter side (the 60 degree field of view is
  // across the longer side)
  const farNow = () => {
    const w = scene.canvas.clientWidth || 1, h = scene.canvas.clientHeight || 1;
    const half = Math.atan(Math.tan(Math.PI / 6) * Math.min(w, h) / Math.max(w, h));
    return 6378137 / Math.sin(Math.atan(0.8 * Math.tan(half)));
  };
  const lookAt = (lon, lat, seconds, distance) => {
    const over = C.Cartesian3.normalize(C.Cartesian3.fromDegrees(lon, lat), new C.Cartesian3());
    camera.cancelFlight();
    camera.flyTo({ destination: C.Cartesian3.multiplyByScalar(over, distance || farNow(), over), duration: seconds,
                   complete: () => scene.requestRender() });
  };
  let home = placeNow(), touched = false;
  const goHome = (seconds) => lookAt(home ? home.lon : -82.5, home && Number.isFinite(home.lat) ? home.lat : 35, seconds);
  goHome(0);
  S.home = home ? { ...home } : null;
  scene.canvas.addEventListener("pointerdown", () => { touched = true; });
  if (!home || home.source !== "saved") {
    grantedPlace().then((place) => { if (!place || widget.isDestroyed()) return; home = place; S.home = { ...place }; if (!touched) goHome(0); });
  }

  // ---- selecting a mark
  const info = group.querySelector(".x-rx-ginfo");
  const select = (i, fly) => {
    if (S.selected !== null && marks[S.selected]) {
      const m = marks[S.selected];
      m.point.pixelSize = m.size; m.point.outlineColor = m.unsure ? m.colour : dark; m.point.outlineWidth = m.unsure ? 2 : 1;
      m.row.classList.remove("x-rx-rowsel");
    }
    S.selected = i;
    if (i === null) { scene.requestRender(); return; }
    const m = marks[i], d = m.row.dataset;
    m.point.pixelSize = 14; m.point.outlineColor = C.Color.WHITE; m.point.outlineWidth = 2;
    m.row.classList.add("x-rx-rowsel");
    if (info) {
      const sw = el("i", `x-sw x-rx-${m.k}`), name = el("b", null, d.n || "");
      const lat = Number(d.lat), lon = Number(d.lon);
      const place = `${Math.abs(lat).toFixed(0)}°${lat >= 0 ? "N" : "S"} ${Math.abs(lon).toFixed(0)}°${lon >= 0 ? "E" : "W"}`;
      const text = el("span", null, ` · ${TYPE[m.k][2]} · ${d.how || ""} · ${d.w || ""} · ${place}${m.unsure ? " (GCAT marks this place as uncertain)" : ""} `);
      const go = el("button", "x-rx-gshow", "Show in the list");
      go.type = "button";
      go.addEventListener("click", () => showRow(m.row));
      info.replaceChildren(sw, name, text, go);
    }
    if (fly) lookAt(Number(d.lon), Number(d.lat), 0.8, Math.min(C.Cartesian3.magnitude(camera.positionWC), farNow()));
    scene.requestRender();
  };
  // The list shows a page of rows at a time: make it long enough to hold this row, then bring the row into view
  const showRow = (row) => {
    const matching = Array.from(group.querySelectorAll('tr.x-rx-row[data-m="1"]'));
    const at = matching.indexOf(row);
    if (at < 0) return;
    const limit = parseInt(group.getAttribute("data-rx-limit"), 10) || 0;
    if (row.hidden || at >= limit) {
      group.setAttribute("data-rx-limit", String(Math.ceil((at + 1) / 10) * 10));
      matching.forEach((r, j) => { r.hidden = j > Math.ceil((at + 1) / 10) * 10 - 1; });
      const shown = group.querySelector(".x-rx-shown"), more = group.querySelector(".x-rx-more");
      const count = Math.min(matching.length, Math.ceil((at + 1) / 10) * 10);
      if (shown) shown.textContent = `Showing ${count.toLocaleString("en-GB")} of ${matching.length.toLocaleString("en-GB")}, newest first`;
      if (more) more.hidden = count >= matching.length;
    }
    row.scrollIntoView({ block: "center", behavior: "smooth" });
  };
  const handler = new C.ScreenSpaceEventHandler(scene.canvas);
  const pickAt = (pos) => {
    const picked = scene.pick(pos);
    return picked && picked.collection === points && Number.isInteger(picked.id) && marks[picked.id].point.show ? picked.id : null;
  };
  handler.setInputAction((c) => { const i = pickAt(c.position); if (i !== null) select(i, false); }, C.ScreenSpaceEventType.LEFT_CLICK);
  // a name beside the pointer on laptops
  const label = el("div", "x-rx-glabel");
  label.hidden = true;
  box.append(label);
  let hoverTimer = null;
  handler.setInputAction((m) => {
    if (hoverTimer) return;
    hoverTimer = setTimeout(() => {
      hoverTimer = null;
      if (widget.isDestroyed()) return;
      const i = pickAt(m.endPosition);
      label.hidden = i === null;
      scene.canvas.style.cursor = i === null ? "" : "pointer";
      if (i !== null) {
        label.textContent = marks[i].row.dataset.n || "";
        label.style.left = `${Math.min(m.endPosition.x + 12, box.clientWidth - 200)}px`;
        label.style.top = `${Math.max(m.endPosition.y - 10, 4)}px`;
      }
    }, 80);
  }, C.ScreenSpaceEventType.MOUSE_MOVE);
  scene.canvas.addEventListener("pointerleave", () => { label.hidden = true; });

  // ---- the page's controls
  const onClick = (e) => {
    const t = e.target && e.target.closest ? e.target : null;
    if (!t) return;
    const tool = t.closest("[data-rx-globe]");
    if (tool && group.contains(tool)) {
      const what = tool.getAttribute("data-rx-globe"), h = Math.max(camera.positionCartographic.height, 1000);
      if (what === "in") camera.zoomIn(h * 0.4); else if (what === "out") camera.zoomOut(h * 0.4 / 0.6); else { select(null); goHome(0.8);
        if (info) info.replaceChildren(el("span", "x-rx-muted", "Turn the globe by dragging it. Select a mark to see the object.")); }
      scene.requestRender();
      return;
    }
    const go = t.closest(".x-rx-goto");
    if (go && group.contains(go)) {
      const i = rows.indexOf(go.closest("tr"));
      if (i >= 0) { select(i, true); box.scrollIntoView({ block: "center", behavior: "smooth" }); }
    }
  };
  document.addEventListener("click", onClick);

  // ---- the filters: the list marks each row (data-m), the marks follow
  const count = group.querySelector("#rx-gcount");
  const sync = () => {
    let shown = 0, matching = 0;
    group.querySelectorAll("tr.x-rx-row").forEach((r) => { if (r.getAttribute("data-m") !== "0") matching += 1; });
    for (const m of marks) { const on = m.row.getAttribute("data-m") !== "0"; m.point.show = on; if (on) shown += 1; }
    if (S.selected !== null && !marks[S.selected].point.show) {
      select(null);
      if (info) info.replaceChildren(el("span", "x-rx-muted", "Turn the globe by dragging it. Select a mark to see the object."));
    }
    S.shown = shown; S.matching = matching;
    if (count) count.textContent = `${shown.toLocaleString("en-GB")} of the ${matching.toLocaleString("en-GB")} ${matching === 1 ? "object" : "objects"} chosen ` +
      `${shown === 1 ? "has" : "have"} a place in GCAT's records and ${shown === 1 ? "is" : "are"} on the globe; the others are in the list only.`;
    scene.requestRender();
  };
  group.addEventListener("x-rx-filtered", sync);
  sync();

  if (wait) wait.hidden = true;
  // the sky and the imagery arrive after the first frame: draw again a few times
  [300, 1000, 2500, 5000, 9000].forEach((ms) => setTimeout(() => { if (!widget.isDestroyed()) scene.requestRender(); }, ms));
  // Dash swaps pages without a reload: when this page goes, so does the globe
  const gone = setInterval(() => {
    if (box.isConnected) return;
    clearInterval(gone);
    document.removeEventListener("click", onClick);
    if (!handler.isDestroyed()) handler.destroy();
    if (!widget.isDestroyed()) widget.destroy();
    S.ready = false;
  }, 1000);
  Object.assign(S, { ready: true, select: (i) => select(i, true), scene,
    screenOf: (i) => { const w = C.SceneTransforms.worldToWindowCoordinates(scene, marks[i].point.position);
      const r = scene.canvas.getBoundingClientRect(); return w ? { x: r.x + w.x, y: r.y + w.y } : null; },
    cameraLonLat: () => { const c = camera.positionCartographic; return { lon: C.Math.toDegrees(c.longitude), lat: C.Math.toDegrees(c.latitude), height: c.height }; },
    facing: (i) => C.Cartesian3.dot(C.Cartesian3.normalize(marks[i].point.position, new C.Cartesian3()), C.Cartesian3.normalize(camera.positionWC, new C.Cartesian3())) > 0.2 });
}
