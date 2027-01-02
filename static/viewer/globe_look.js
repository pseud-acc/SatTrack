// The Earth's look, shared by the tracker (static/viewer/viewer.js) and Events > Close passes
// (static/viewer/close_passes.js): the imagery's dimming, day and night, the sky, the Sun, the city lights and the
// software-drawing settings (look refresh, 2026). Each globe builds its own Cesium objects from these, so a change here
// changes both. Every file named here is served by the app itself (/static/...): nothing is fetched from elsewhere.

export const EARTH_LOOK = { brightness: 0.55, contrast: 1.2, saturation: 0.8, gamma: 1.1 };
// Day and night: the globe is lit from the Sun's place at the time on the widget's clock. NIGHT_SHADE is how much of
// Cesium's night darkening is applied (1: its full darkening, the night side at 30% of the day side; 0: none). The owner
// asked for a slightly darker night (12 Dec 2026): 0.9 puts the night side at about 37% of the day side.
export const NIGHT_SHADE = 0.9;
export const nightLevel = (shade) => 1 - 0.7 * shade;   // the night side's brightness as a share of the day side's
// The sky behind the globe: NASA's Deep Star Maps 2020 as the six faces of Cesium's sky box (vendor/sky_faces.py
// builds them), a set of 2048 px faces and, for screens under 768 px wide, a 1024 px set (a quarter of the download).
export const SKY_URL = "/static/sky/";
export const narrowScreen = () => Math.min(window.innerWidth || Infinity, (window.screen && window.screen.width) || Infinity) < 768;
// Sea ice, which Natural Earth II leaves out: a typical March from 2013 to 2024, clear where there
// is none (vendor/sea_ice.py, D-154). The one place its address is written: app/core/viewer.py reads this line.
export const ICE_URL = "/static/ice/sea-ice-march.png";
// City lights on the night side (owner, 13 Dec 2026: on, with no switch): NASA's Black Marble 2016 with everything but
// the lights made clear (vendor/night_lights.py), drawn only where the globe is in night. The globe's night shading darkens
// every layer, this one included, so it is brightened by as much as the night side is dimmed.
export const LIGHTS_URL = "/static/lights/black-marble-2016-";
// brightness 2.1 was set against a night shade of 0.75; it is scaled to keep that strength (addCityLights)
export const LIGHTS_LOOK = { brightness: 2.1, contrast: 1, saturation: 1, gamma: 1, hue: 0, alpha: 1 };
// The share of each side of the canvas drawn when WebGL is drawn in software: 0.74 of each side is 0.55 of the pixels,
// which brings the look refresh's edge-to-edge canvas (1366 x 852 at the tests' 1366 x 900 window) back to the pixel
// count of the canvas before it (1000 x 630): sqrt(630000 / 1163832) = 0.736. A fixed number rather than one worked out
// from the window, so every window size is scaled alike (D-090, note of 15 Dec 2026).
export const SOFTWARE_RESOLUTION_SCALE = 0.74;

// Browsers that draw WebGL on the processor instead of a graphics card (D-090, note of 15 Dec 2026): Chrome's
// SwiftShader (GitHub's runners, and Chrome on a device whose graphics driver is blocklisted), Windows' WARP ("Microsoft
// Basic Render Driver", a PC without a working graphics driver) and Mesa's llvmpipe and softpipe (Linux without one).
// Read from the unmasked renderer string (WEBGL_debug_renderer_info, else RENDERER); anything else, or no string at
// all, counts as a graphics card, so a visitor with one keeps the full look.
const SOFTWARE_RENDERER = /swiftshader|microsoft basic render driver|\bwarp\b|llvmpipe|softpipe/i;
export function softwareRenderer(renderer) {
  return typeof renderer === "string" && SOFTWARE_RENDERER.test(renderer);
}

// The renderer string of a scene's WebGL context, or null
export function webglRenderer(scene) {
  try {
    const gl = scene.context._gl, ext = gl.getExtension("WEBGL_debug_renderer_info");
    return ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : gl.getParameter(gl.RENDERER);
  } catch (e) { return null; }
}

// The sky box for one set of faces ("nasa-2k" or "nasa-1k")
export function makeSkyBox(Cesium, folder) {
  const face = (f) => `${SKY_URL}${folder}/${f}.jpg`;
  return new Cesium.SkyBox({ sources: {
    positiveX: face("px"), negativeX: face("mx"), positiveY: face("py"), negativeY: face("my"),
    positiveZ: face("pz"), negativeZ: face("mz") } });
}

// The sea ice, just above the Earth's own picture and under the city lights, dimmed like the rest of the Earth. Without
// the file the sea is drawn open, as before. Returns the layer.
export function addSeaIce(Cesium, scene, onReady, onError) {
  const layer = Cesium.ImageryLayer.fromProviderAsync(
    Cesium.SingleTileImageryProvider.fromUrl(ICE_URL, { rectangle: Cesium.Rectangle.MAX_VALUE }));
  layer.errorEvent.addEventListener((e) => { if (onError) onError(e); });
  layer.readyEvent.addEventListener(() => { if (onReady) onReady(); scene.requestRender(); });
  scene.imageryLayers.add(layer, 1);
  return Object.assign(layer, EARTH_LOOK);
}

// The city lights layer, added to the scene's imagery (seen on the night side only). Returns { layer, file }.
export function addCityLights(Cesium, scene, onReady, onError) {
  const small = narrowScreen() || Cesium.ContextLimits.maximumTextureSize < 5400;
  const file = LIGHTS_URL + (small ? "phone" : "wide") + ".png";
  const layer = Cesium.ImageryLayer.fromProviderAsync(
    Cesium.SingleTileImageryProvider.fromUrl(file, { rectangle: Cesium.Rectangle.MAX_VALUE }),
    { dayAlpha: 0, nightAlpha: 1 });
  if (onError) layer.errorEvent.addEventListener(onError);
  layer.readyEvent.addEventListener(() => { if (onReady) onReady(); scene.requestRender(); });
  scene.imageryLayers.add(layer);
  Object.assign(layer, LIGHTS_LOOK);   // after the add: every added layer is given the Earth's look
  // as bright on the darker night side as they were at a night shade of 0.75 (brightened by as much as it dimmed)
  layer.brightness = LIGHTS_LOOK.brightness * nightLevel(0.75) / nightLevel(NIGHT_SHADE);
  return { layer, file };
}

// The blue rim of air round the Earth (owner, 12 Dec 2026: Cesium's shell "looks a bit pixilated - can it be made
// smoother and softer?"). Cesium's own atmosphere shell, seen from this far out, is a bright line one pixel wide with
// stepped edges. The rim is drawn here instead, as one pass over the finished picture: for each pixel,
// how far its line of sight passes above the Earth's edge, and a blue glow that falls off smoothly with that height
// (never thinner than about three screen pixels, so it cannot step), a little of it over the Earth's edge too, as
// haze. Brightest on the sunlit side, faint on the night side. Globe only: the flat map has no edge.
export const RIM_SHADER = `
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

// The soft rim (RIM_SHADER) as a step over the finished picture, on the globe only. Returns the stage.
export function addRim(Cesium, scene) {
  const stage = scene.postProcessStages.add(new Cesium.PostProcessStage({ name: "sattrack_rim", fragmentShader: RIM_SHADER,
    uniforms: {
      strength: () => (scene.mode === Cesium.SceneMode.SCENE3D ? 1 : 0),
      metresPerPixel: () => {
        const f = scene.camera.frustum, h = scene.canvas.clientHeight || 1;
        return f.fovy ? 2 * Cesium.Cartesian3.magnitude(scene.camera.positionWC) * Math.tan(f.fovy / 2) / h : 1e9;
      } } }));
  if (scene.skyAtmosphere) scene.skyAtmosphere.show = false;
  return stage;
}

// The Moon in its true place (Cesium's own), drawn three times its true size so it can be seen (owner, 12 Dec 2026:
// "x3 is better"); the unlit part glows faintly, so the disc can be found near new Moon. onError: its material failed
// (the Moon is still drawn, with Cesium's own).
export function addMoon(Cesium, scene, onError) {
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
  } catch (e) { if (onError) onError(e); }
  scene.moon.show = true;
  return scene.moon;
}
