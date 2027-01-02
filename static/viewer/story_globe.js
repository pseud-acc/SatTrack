// A light globe that shows one thing at a time (front page round 7, 27 Dec 2026). WebGL only, no library: the Earth
// (Natural Earth with measured sea ice, day and night with NASA's city lights), every object in orbit as a dot, and lines and labels over it.
// The page tells it what to show (show({...})); it turns there by itself.
//
// One rule holds the picture together: dots, paths and the Earth all go through the same projection, and a satellite's
// path is drawn from the same two vectors as its dot (home_worker.js states()), so a dot is always on its line
// (tests/e2e/test_home.py measures it).
const RAD = Math.PI / 180, EYE = 9, K = Math.sqrt(EYE * EYE - 1), TURN = 7.2921159e-5;
const axesAt = (lat, lon) => { const a = lat * RAD, o = lon * RAD;
  return { c: place(lat, lon), r: [-Math.sin(o), Math.cos(o), 0], u: [-Math.sin(a) * Math.cos(o), -Math.sin(a) * Math.sin(o), Math.cos(a)] }; };
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
export const place = (lat, lon, r = 1) => { const a = lat * RAD, o = lon * RAD;
  return [r * Math.cos(a) * Math.cos(o), r * Math.cos(a) * Math.sin(o), r * Math.sin(a)]; };

const DOT_VS = `attribute vec3 p,q;attribute vec2 w;attribute vec4 m;uniform vec3 r,u,c,hot;uniform vec2 ctr,sz;
uniform float R,g,t,dp,fade,year,mode,small;uniform vec3 kind[4];varying vec4 col;
void main(){float a=w.x*t;vec3 e=(p*cos(a)+q*sin(a))*(1.+w.y*t);vec3 P=vec3(e.x*cos(g)+e.y*sin(g),-e.x*sin(g)+e.y*cos(g),e.z);
vec3 s=vec3(dot(P,r),dot(P,u),dot(P,c)),E=vec3(0,0,${EYE}.),D=s-E;float k=clamp(-dot(E,D)/dot(D,D),0.,1.);
bool hid=!(dot(p,p)>0.)||(k<1.&&length(E+k*D)<.998)||s.z>${EYE}.-.2;
vec3 grey=vec3(.62,.68,.77),blue=vec3(.41,.77,.97),kc=m.x>.5?blue:grey;float A=m.x>.5?.85:.42,S=(m.x>.5?1.7:1.35)*small;
if(mode>.5&&mode<1.5)A*=mix(1.,.28,fade);
if(mode>1.5&&mode<2.5){if(m.y>.5){kc=mix(kc,hot,fade);A=1.;S=mix(S,m.z,fade);}else A*=mix(1.,.16,fade);}
if(mode>3.5){kc=kind[int(m.y+.5)];A=m.x>.5?.85:.8;S=(m.x>.5?1.7:1.5)*small;}
else if(mode>2.5){if(m.w>year)hid=true;else if(year-m.w<1.5&&m.w>0.&&fade<.999){kc=vec3(1.);S=3.*small;A=1.;}}
col=vec4(kc,A);gl_PointSize=S*dp;vec2 o=ctr+R*vec2(s.x,-s.y)*${K}/(${EYE}.-s.z);
gl_Position=hid?vec4(9,9,9,1):vec4(o.x/sz.x*2.-1.,1.-o.y/sz.y*2.,0,1);}`;
const DOT_FS = `precision mediump float;varying vec4 col;void main(){float d=length(gl_PointCoord-.5);if(d>.5)discard;
gl_FragColor=vec4(col.rgb*col.a,col.a)*smoothstep(.5,.3,d);}`;
const EARTH_VS = `attribute vec2 a;void main(){gl_Position=vec4(a,0,1);}`;
const EARTH_FS = `precision highp float;uniform vec3 r,u,c,sun;uniform vec2 ctr,sz;uniform float R,dp,lit,F,g,stars,moonIn;uniform sampler2D day,night,face,ice;uniform float iced;
uniform samplerCube sky;uniform vec3 moon;
// What lies behind the Earth along the direction d (Earth-fixed): the stars, the Moon at three times its size with the
// Sun's light on it, and the Sun
vec3 behind(vec3 d){vec3 i=vec3(d.x*cos(g)-d.y*sin(g),d.x*sin(g)+d.y*cos(g),d.z);vec3 k=stars>.5?textureCube(sky,i).rgb:vec3(.02,.027,.05);
float z=dot(d,moon);if(z>.99){vec3 e=normalize(cross(vec3(0,0,1),moon)),n=cross(moon,e);vec2 o=vec2(-dot(d,e),dot(d,n))/.01361;float q=dot(o,o);
if(q<1.){vec3 N=-e*o.x+n*o.y-moon*sqrt(1.-q);vec3 t=moonIn>.5?texture2D(face,vec2(.5+asin(o.x/max(sqrt(1.-o.y*o.y),.001))/6.2831853,.5-asin(o.y)/3.14159265)).rgb:vec3(.6);
k=mix(k,t*(.22+1.1*max(0.,dot(N,sun))),smoothstep(1.,.9,q));}}
float a=acos(clamp(dot(d,sun),-1.,1.))*57.29578;
return k+vec3(1.,.96,.86)*(smoothstep(.75,.45,a)+.75*exp(-a*1.1)+.16*exp(-a*.22));}
void main(){vec2 s=(vec2(gl_FragCoord.x,sz.y*dp-gl_FragCoord.y)/dp-ctr)/R;s.y=-s.y;vec3 D=vec3(s/${K},-1.),E=vec3(0,0,${EYE}.);
float A=dot(D,D),B=dot(E,D),Q=B*B-A*(${EYE * EYE - 1}.),b=length(E-B/A*D);
if(Q<0.){vec2 v=s*R/F;gl_FragColor=vec4(behind(normalize(r*v.x+u*v.y-c))+vec3(.25,.55,.95)*exp(-(b-1.)*26.)*.55,1.);return;}
vec3 h=E+D*(-B-sqrt(Q))/A,e=h.x*r+h.y*u+h.z*c;vec2 t=vec2(atan(e.y,e.x)/6.2831853+.5,.5-asin(clamp(e.z,-1.,1.))/3.14159265);
vec4 w=texture2D(ice,t);vec3 q=pow(mix(texture2D(day,t).rgb,w.rgb,w.a*iced),vec3(1.1));float l=smoothstep(-.15,.35,dot(e,sun));q*=mix(.3,.78,l);
q+=texture2D(night,t).rgb*vec3(1.,.82,.55)*(1.-l)*.38*lit;
q+=vec3(.2,.45,.85)*pow(1.-max(0.,dot(h,normalize(E-h))),3.)*.6;gl_FragColor=vec4(q,1.);}`;

function program(gl, vs, fs) {
  const p = gl.createProgram();
  for (const [kind, text] of [[gl.VERTEX_SHADER, vs], [gl.FRAGMENT_SHADER, fs]]) {
    const s = gl.createShader(kind);
    gl.shaderSource(s, text); gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS) && !gl.isContextLost()) throw new Error(gl.getShaderInfoLog(s));
    gl.attachShader(p, s);
  }
  gl.linkProgram(p);
  const at = {};
  p.u = (name) => (name in at ? at[name] : (at[name] = gl.getUniformLocation(p, name)));
  return p;
}

// The Sun's direction, Earth-fixed (Astronomical Almanac's low-precision formula, good to 0.01 degrees)
function sunAt(ms, gmst) {
  const n = ms / 864e5 - 10957.5, g = (357.528 + 0.9856003 * n) * RAD;
  const L = (280.46 + 0.9856474 * n + 1.915 * Math.sin(g) + 0.02 * Math.sin(2 * g)) * RAD, e = 23.439 * RAD;
  const x = Math.cos(L), y = Math.cos(e) * Math.sin(L), c = Math.cos(gmst), s = Math.sin(gmst);
  return [x * c + y * s, -x * s + y * c, Math.sin(e) * Math.sin(L)];
}

// The Moon's direction, Earth-fixed (Astronomical Almanac's low-precision formula, good to 0.3 degrees)
function moonAt(ms, gmst) {
  const T = (ms / 864e5 - 10957.5) / 36525, s = (a, b) => Math.sin((a + b * T) * RAD);
  const L = (218.32 + 481267.881 * T + 6.29 * s(135, 477198.87) - 1.27 * s(259.3, -413335.36) + 0.66 * s(235.7, 890534.22)
    + 0.21 * s(269.9, 954397.74) - 0.19 * s(357.5, 35999.05) - 0.11 * s(186.5, 966404.03)) * RAD;
  const B = (5.13 * s(93.3, 483202.02) + 0.28 * s(228.2, 960400.89) - 0.28 * s(318.3, 6003.15) - 0.17 * s(217.6, -407332.21)) * RAD, e = 23.439 * RAD;
  const x = Math.cos(B) * Math.cos(L), k = Math.cos(B) * Math.sin(L), z = Math.sin(B), y = Math.cos(e) * k - Math.sin(e) * z;
  const c = Math.cos(gmst), n = Math.sin(gmst);
  return [x * c + y * n, -x * n + y * c, Math.sin(e) * k + Math.cos(e) * z];
}

// The opening (owner, 17 and 18 Dec 2026): from a little further out, on a view with the Sun, and the Moon when both fit,
// against the Milky Way, then at once one slow move round to a sunlit land view, passing a view with the Moon on the way
// when it did not fit the first one.
const OPEN = { seconds: 10, passing: 14, zoom: 0.62, wide: 80 }, WIDE = 60;   // wide: degrees of sky across the frame's wider side
const LAND_VIEWS = [{ lon: 15, lat: 20 }, { lon: 100, lat: 25 }, { lon: -80, lat: 10 }];

export class StoryGlobe {
  // canvas: the globe; over: lines and labels; frame(): {x, y, r} in px, where the Earth sits and its radius
  // ice: the sea ice, clear where there is none (vendor/sea_ice.py); without it the sea is drawn open
  // starsAfter: a promise the stars and the Moon (3 MB) wait for, where the satellites should come first
  constructor(canvas, over, { earth, ice, lights, sky, frame, font, starsAfter, touch }) {
    this.canvas = canvas; this.over = over; this.frame = frame; this.font = font;
    const gl = this.gl = canvas.getContext("webgl", { alpha: false, antialias: true, powerPreference: "low-power" });
    if (!gl) throw new Error("no WebGL");
    this.ctx = over.getContext("2d");
    this.cam = { lat: 20, lon: 20, zoom: 1 }; this.to = { ...this.cam }; this.spin = true;
    this.scene = { mode: 0 }; this.since = performance.now(); this.still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    this.data = null; this.frames = 0; this.live = true; this.seen = true; this.last = 0;
    this.build();
    this.pictures = Promise.all([this.picture(earth, "day"), ice && this.picture(ice, "ice").catch(() => null), this.picture(lights, "night").catch(() => null),
      Promise.resolve(starsAfter).then(() => this.live && sky && this.stars(sky)).catch(() => null), Promise.resolve(starsAfter).then(() => this.live && sky && this.picture(`${sky}moon.jpg`, "moon")).catch(() => null)]);
    canvas.addEventListener("webglcontextlost", (e) => e.preventDefault());
    canvas.addEventListener("webglcontextrestored", () => { this.build(); this.upload(); });
    this.watch = new IntersectionObserver((es) => { this.seen = es[es.length - 1].isIntersecting; this.wake(); });
    this.watch.observe(canvas);
    this.onShow = () => this.wake();
    document.addEventListener("visibilitychange", this.onShow);
    this.drag(touch);
  }

  build() {
    const gl = this.gl;
    this.dots = program(gl, DOT_VS, DOT_FS); this.earth = program(gl, EARTH_VS, EARTH_FS);
    this.quad = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, this.quad);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    this.stateBuf = gl.createBuffer(); this.markBuf = gl.createBuffer(); this.tex = {};
    for (const [name, img] of Object.entries(this.images || {})) this.texture(name, img);
    if (this.faces) this.cube();
  }

  async picture(url, name) {
    const img = new Image();
    img.src = url; await img.decode();
    (this.images = this.images || {})[name] = img;
    this.texture(name, img);
  }

  // The Milky Way and the stars (NASA's Deep Star Maps 2020 as the six faces of a cube, vendor/sky_faces.py)
  async stars(base) {
    const folder = Math.min(innerWidth, screen.width || innerWidth) < 768 ? "nasa-1k" : "nasa-2k";
    this.faces = await Promise.all(["px", "mx", "py", "my", "pz", "mz"].map(async (f) => { const i = new Image(); i.src = `${base}${folder}/${f}.jpg`; await i.decode(); return i; }));
    this.cube();
  }

  cube() {
    const gl = this.gl;
    this.sky = gl.createTexture(); gl.bindTexture(gl.TEXTURE_CUBE_MAP, this.sky);
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, true);   // the faces are stored top row up (vendor/sky_faces.py), as Cesium takes them
    this.faces.forEach((img, i) => gl.texImage2D(gl.TEXTURE_CUBE_MAP_POSITIVE_X + i, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, img));
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
    gl.texParameteri(gl.TEXTURE_CUBE_MAP, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    for (const w of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_CUBE_MAP, w, gl.CLAMP_TO_EDGE);
  }

  texture(name, img) {
    const gl = this.gl, t = this.tex[name] = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, t);
    const as = name === "ice" ? gl.RGBA : gl.RGB;
    gl.texImage2D(gl.TEXTURE_2D, 0, as, as, gl.UNSIGNED_BYTE, img);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
  }

  // the worker's message: states, and with the first one the ids, flags and years
  set(msg) {
    this.data = { ...(this.data || {}), ...msg };
    if (msg.ids) this.row = new Map(Array.from(msg.ids, (id, i) => [id, i]));
    this.upload(); this.wake();
  }

  upload() {
    if (!this.data) return;
    const gl = this.gl;
    gl.bindBuffer(gl.ARRAY_BUFFER, this.stateBuf); gl.bufferData(gl.ARRAY_BUFFER, this.data.states, gl.DYNAMIC_DRAW);
    this.marks();
  }

  marks() {   // per dot: working, picked out by the story (or its kind, in mode 4), its size when picked, launch year
    if (!this.data) return;
    const { count, flags, years } = this.data, pick = this.scene.mode === 4 ? flags.working.map((w, i) => (w ? 0 : flags.rocket_stage[i] ? 2 : flags.debris[i] ? 3 : 1)) : flags[this.scene.flag], size = this.scene.size || 4, m = new Float32Array(4 * count);
    for (let i = 0; i < count; i++) { m[4 * i] = flags.working[i]; m[4 * i + 1] = pick ? pick[i] : 0; m[4 * i + 2] = size; m[4 * i + 3] = years[i]; }
    const gl = this.gl;
    gl.bindBuffer(gl.ARRAY_BUFFER, this.markBuf); gl.bufferData(gl.ARRAY_BUFFER, m, gl.DYNAMIC_DRAW);
  }

  // scene: {mode: 0 all · 1 dimmed · 2 picked out by `flag` · 3 year by year · 4 each kind in its
  // own colour, kinds: [working, inactive, rocket stages, debris] as [r, g, b] out of 255, hot: "#rrggbb", view: {lat, lon, zoom} or a
  // function giving it, spin, draw(pen), instant: true for no fade (a press or a pointer moving down a list)}
  show(scene) {
    this.path = null; this.scene = scene; this.sides = new Map(); this.since = scene.instant ? -Infinity : performance.now(); this.spin = !!scene.spin; this.marks();
    const v = (typeof scene.view === "function" ? scene.view(this) : scene.view) || {};
    this.to = { lat: v.lat ?? 22, lon: v.lon, zoom: v.zoom || 1 };
    this.wake();
  }

  // Where a direction in the sky (Earth-fixed) falls on screen seen from over (lat, lon), or null when behind the camera
  skyAt(v, lat, lon, wide = WIDE) {
    const W = this.canvas.clientWidth, H = this.canvas.clientHeight, f = this.frame(W, H), A = axesAt(lat, lon), d = -dot(v, A.c);
    const F = Math.max(W, H) / 2 / Math.tan(wide / 2 * RAD);
    return d > 0.05 ? [f.x + F * dot(v, A.r) / d, f.y - F * dot(v, A.u) / d] : null;
  }

  // The opening's views, looked for on a grid: the Sun (or Moon) in the clear part of the frame, off the Earth
  open() {
    const W = this.canvas.clientWidth, H = this.canvas.clientHeight, f = this.frame(W, H), now = Date.now(), s = sunAt(now, this.gmst), m = moonAt(now, this.gmst);
    const clear = f.clear || [0, 0, W, H], pad = Math.min(46, H * 0.12), R = f.r * OPEN.zoom;
    const good = (v, lat, lon, wide, r) => { const q = this.skyAt(v, lat, lon, wide); if (!q) return 0;
      const off = Math.hypot(q[0] - f.x, q[1] - f.y) - r, edge = Math.min(q[0] - clear[0], clear[2] - q[0], q[1] - clear[1], clear[3] - q[1]);
      return off > pad * 0.7 && edge > pad * 0.6 ? Math.min(off, edge, 90) : 0; };
    let both = null, sun = null, moon = null; const suns = [];
    for (let lat = -50; lat <= 50; lat += 2.5) for (let lon = -180; lon < 180; lon += 2.5) {
      const a = good(s, lat, lon, OPEN.wide, R), b = good(m, lat, lon, OPEN.wide, R), c = good(m, lat, lon, 70, f.r * 0.8), calm = Math.abs(lat) * 0.3;
      if (a && b && (!both || a + b - calm > both.is)) both = { lat, lon, is: a + b - calm };
      if (a) suns.push({ lat, lon, is: a - calm });
      if (c && (!moon || c - calm > moon.is)) moon = { lat, lon, is: c - calm };
    }
    const noon = Math.atan2(s[1], s[0]) / RAD, gap = (a, b) => Math.abs((((a - b + 540) % 360) + 360) % 360 - 180);
    const land = LAND_VIEWS.reduce((x, v) => (gap(v.lon, noon) < gap(x.lon, noon) ? v : x));
    // of the views with the Sun, one where the move carries it across the frame, not straight out of it
    const next = moon || land, side = (v) => Math.sign(this.skyAt(s, v.lat, v.lon, OPEN.wide)[0] - f.x) * Math.sign((((next.lon - v.lon + 540) % 360) + 360) % 360 - 180);
    for (const v of suns) { v.is -= side(v) > 0 ? 60 : 0; if (!sun || v.is > sun.is) sun = v; }
    const views = [both || sun, both ? null : moon, land].filter(Boolean);
    this.opening = { sun: !!(both || sun), moon: !!(both || moon) };
    if (views.length < 2) return;
    let lon = views[0].lon;
    this.path = { from: performance.now(), views: views.map((v) => { lon += (((v.lon - lon + 540) % 360) + 360) % 360 - 180; return { lat: v.lat, lon }; }) };
    Object.assign(this.cam, this.path.views[0], { zoom: OPEN.zoom });
    this.wake();
  }

  travel(now) {
    const P = this.path, n = P.views.length, u = this.still ? 0 : Math.min(1, (now - P.from) / 1000 / (n > 2 ? OPEN.passing : OPEN.seconds)), k = 0.5 - 0.5 * Math.cos(Math.PI * u);
    // a smooth curve through the views (Catmull-Rom), so it never stops or turns sharply at the one in the middle
    // and slows to a quarter of its speed there, so the Moon can be seen; it sets off at once and ends gently
    const at = u * (n - 1), i = Math.min(n - 2, Math.floor(at)), q = at - i, end = i === n - 2 ? 0 : 0.25;
    const t = (q * q * q - 2 * q * q + q) * (i ? 0.25 : 0.05) + 3 * q * q - 2 * q * q * q + (q * q * q - q * q) * end, V = (j) => P.views[Math.max(0, Math.min(n - 1, j))];
    for (const c of ["lat", "lon"]) { const [a, b, d, e] = [V(i - 1)[c], V(i)[c], V(i + 1)[c], V(i + 2)[c]];
      this.cam[c] = 0.5 * (2 * b + (d - a) * t + (2 * a - 5 * b + 4 * d - e) * t * t + (3 * b - a - 3 * d + e) * t * t * t); }
    this.cam.zoom = OPEN.zoom + (1 - OPEN.zoom) * k; this.wide = OPEN.wide + (WIDE - OPEN.wide) * k;
    if (u >= 1) { this.path = null; this.turnFrom = now; this.to = { lat: this.cam.lat, lon: undefined, zoom: 1 }; }
  }

  // Where the Sun and the Moon are on screen now, or null (for the browser checks)
  get lights() {
    const t = Date.now(), at = (v) => this.skyAt(v, this.cam.lat, this.cam.lon, this.wide);
    return { sun: at(sunAt(t, this.gmst)), moon: at(moonAt(t, this.gmst)), earth: [...this.ctr, this.R] };
  }

  get seconds() { return this.data ? (Date.now() - this.data.when) / 1000 : 0; }
  get gmst() { return (this.data ? this.data.gmst : 0) + this.seconds * TURN; }
  // the satellite in row i, Earth-fixed, `ahead` radians along its path from where it is now
  at(i, ahead = 0) {
    const s = this.data.states, o = 8 * i, a = s[o + 6] * this.seconds + ahead, far = 1 + s[o + 7] * this.seconds, c = Math.cos(a), n = Math.sin(a), g = this.gmst;
    const x = (s[o] * c + s[o + 3] * n) * far, y = (s[o + 1] * c + s[o + 4] * n) * far, z = (s[o + 2] * c + s[o + 5] * n) * far;
    return [x * Math.cos(g) + y * Math.sin(g), -x * Math.sin(g) + y * Math.cos(g), z];
  }
  under(i) { const p = this.at(i), r = Math.hypot(...p); return { lat: Math.asin(p[2] / r) / RAD, lon: Math.atan2(p[1], p[0]) / RAD }; }

  axes() { return axesAt(this.cam.lat, this.cam.lon); }

  // Earth-fixed point -> [x, y, in view]
  project(P) {
    const { r, u, c } = this.ax, s = [dot(P, r), dot(P, u), dot(P, c)], D = [s[0], s[1], s[2] - EYE];
    const k = Math.max(0, Math.min(1, EYE * (EYE - s[2]) / dot(D, D))), near = Math.hypot(k * D[0], k * D[1], EYE + k * D[2]);
    const f = this.R * K / (EYE - s[2]);
    return [this.ctr[0] + f * s[0], this.ctr[1] - f * s[1], !(k < 1 && near < 0.997) && s[2] < EYE - 0.2];
  }

  // true once the view has stopped: not being dragged, flown or turned, and eased to within a hair of where it was sent.
  // Easing counts drawn frames, so on a slow machine it can take many seconds; waiting a fixed time proves nothing.
  get atRest() {
    const { cam, to } = this, off = (a, b) => b === undefined ? 0 : Math.abs(((b - a + 540) % 360 + 360) % 360 - 180);
    return this.frames > 0 && !this.path && !this.held && !(this.spin && !this.still)
      && off(cam.lat, to.lat) < 0.005 && off(cam.lon, to.lon) < 0.005 && Math.abs(to.zoom - cam.zoom) < 0.001 && Math.abs((this.wide || WIDE) - WIDE) < 0.001;
  }

  wake() { if (this.live && !this.raf && this.seen && !document.hidden) { this.last = 0; this.raf = requestAnimationFrame((t) => this.tick(t)); } }

  tick(now) {
    this.raf = null;
    if (!this.live || !this.seen || document.hidden) return;
    const dt = this.last ? Math.min(0.05, (now - this.last) / 1000) : 0.016;
    this.last = now; this.draw(now, dt); this.frames++;
    this.raf = requestAnimationFrame((t) => this.tick(t));
  }

  draw(now, dt) {
    const gl = this.gl, W = this.canvas.clientWidth, H = this.canvas.clientHeight, dp = Math.min(2, devicePixelRatio || 1);
    if (!W || !H) return;
    const w = Math.round(W * dp), h = Math.round(H * dp);
    if (this.canvas.width !== w || this.canvas.height !== h) { this.canvas.width = this.over.width = w; this.canvas.height = this.over.height = h; }
    const ease = this.still ? 1 : 1 - Math.exp(-dt * 3.2), cam = this.cam, to = this.to;
    if (this.path && this.held) this.path = null;
    if (this.path) this.travel(now);
    else if (!this.held) {
      if (to.lat !== undefined) cam.lat += (to.lat - cam.lat) * ease;
      if (to.lon !== undefined) cam.lon += (((to.lon - cam.lon + 540) % 360 + 360) % 360 - 180) * ease;
      if (this.spin && !this.still) cam.lon += dt * 3 * Math.min(1, (now - (this.turnFrom || 0)) / 2500);
    }
    if (!this.path) { cam.zoom += (to.zoom - cam.zoom) * ease; this.wide = (this.wide || WIDE) + (WIDE - (this.wide || WIDE)) * ease; }
    const f = this.frame(W, H);
    this.ctr = [f.x, f.y]; this.R = f.r * (cam.zoom > 1 ? 1 + (cam.zoom - 1) * f.grow : cam.zoom); this.ax = this.axes();
    const age = (now - this.since) / 1000, fade = this.still ? 1 : Math.min(1, age / 1.2), S = this.scene;
    const span = S.years ? S.years[1] - S.years[0] : 0;
    this.year = S.years ? (this.still ? S.years[1] : Math.min(S.years[1], S.years[0] + Math.max(0, age - 0.6) * 8)) : 9999;
    gl.viewport(0, 0, w, h); gl.clearColor(0.02, 0.027, 0.05, 1); gl.clear(gl.COLOR_BUFFER_BIT);
    gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    const use = (p) => { gl.useProgram(p); gl.uniform3fv(p.u("r"), this.ax.r); gl.uniform3fv(p.u("u"), this.ax.u); gl.uniform3fv(p.u("c"), this.ax.c);
      gl.uniform2fv(p.u("ctr"), this.ctr); gl.uniform2f(p.u("sz"), W, H); gl.uniform1f(p.u("R"), this.R); gl.uniform1f(p.u("dp"), dp); };
    if (this.tex.day) {
      const p = this.earth; use(p);
      gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, this.tex.day); gl.uniform1i(p.u("day"), 0);
      gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, this.tex.night || this.tex.day); gl.uniform1i(p.u("night"), 1);
      gl.uniform1f(p.u("lit"), this.tex.night ? 1 : 0); gl.activeTexture(gl.TEXTURE0);
      const g = this.data ? this.gmst : 0;
      gl.uniform3fv(p.u("sun"), sunAt(Date.now(), g)); gl.uniform3fv(p.u("moon"), moonAt(Date.now(), g)); gl.uniform1f(p.u("g"), g);
      gl.uniform1f(p.u("F"), Math.max(W, H) / 2 / Math.tan(this.wide / 2 * RAD));
      gl.activeTexture(gl.TEXTURE2); gl.bindTexture(gl.TEXTURE_2D, this.tex.moon || this.tex.day); gl.uniform1i(p.u("face"), 2); gl.uniform1f(p.u("moonIn"), this.tex.moon ? 1 : 0);
      gl.activeTexture(gl.TEXTURE3); gl.bindTexture(gl.TEXTURE_CUBE_MAP, this.sky || null); gl.uniform1i(p.u("sky"), 3); gl.uniform1f(p.u("stars"), this.sky ? 1 : 0); gl.activeTexture(gl.TEXTURE0);
      gl.activeTexture(gl.TEXTURE4); gl.bindTexture(gl.TEXTURE_2D, this.tex.ice || this.tex.day); gl.uniform1i(p.u("ice"), 4); gl.uniform1f(p.u("iced"), this.tex.ice ? 1 : 0); gl.activeTexture(gl.TEXTURE0);
      const a = gl.getAttribLocation(p, "a");
      gl.bindBuffer(gl.ARRAY_BUFFER, this.quad); gl.enableVertexAttribArray(a); gl.vertexAttribPointer(a, 2, gl.FLOAT, false, 0, 0);
      gl.drawArrays(gl.TRIANGLES, 0, 3); gl.disableVertexAttribArray(a);
    }
    if (this.data) {
      const p = this.dots, hot = S.hot || "#ffffff"; use(p);
      gl.uniform1f(p.u("g"), this.gmst); gl.uniform1f(p.u("t"), this.seconds); gl.uniform1f(p.u("fade"), S.years ? (this.year < S.years[1] ? fade * 0.99 : 1) : fade);
      gl.uniform1f(p.u("mode"), S.mode || 0); gl.uniform1f(p.u("year"), this.year); gl.uniform1f(p.u("small"), f.small || 1);
      gl.uniform3f(p.u("hot"), ...[1, 3, 5].map((i) => parseInt(hot.slice(i, i + 2), 16) / 255));
      if (S.kinds) gl.uniform3fv(p.u("kind[0]"), S.kinds.flat().map((v) => v / 255));
      const set = (name, n, stride, off) => { const a = gl.getAttribLocation(p, name); gl.enableVertexAttribArray(a); gl.vertexAttribPointer(a, n, gl.FLOAT, false, stride, off); return a; };
      gl.bindBuffer(gl.ARRAY_BUFFER, this.stateBuf); const on = [set("p", 3, 32, 0), set("q", 3, 32, 12), set("w", 2, 32, 24)];
      gl.bindBuffer(gl.ARRAY_BUFFER, this.markBuf); on.push(set("m", 4, 16, 0));
      gl.drawArrays(gl.POINTS, 0, this.data.count); on.forEach((a) => gl.disableVertexAttribArray(a));
    }
    const x = this.ctx; x.setTransform(dp, 0, 0, dp, 0, 0); x.clearRect(0, 0, W, H);
    if (S.draw && this.data) { const pen = this.pen(x, W, H, fade); S.draw(pen); pen.labels(); }
  }

  pen(x, W, H, fade) {
    const g = this, hot = this.scene.hot || "#ffffff", marks = [], drawn = [];
    return {
      globe: g, fade, hot, W, H, x,
      // a line through Earth-fixed points; the part behind the Earth fainter (behind: its share of the strength)
      line(points, { colour = hot, width = 1.5, strength = 1, behind = 0.13 } = {}) {
        const q = points.map((P) => g.project(P)); x.strokeStyle = colour; x.lineWidth = width;
        for (const p of q) if (p[2]) drawn.push(p);
        for (const front of [true, false]) {
          if (!front && !behind) continue;
          x.globalAlpha = fade * strength * (front ? 1 : behind); x.beginPath();
          for (let i = 1; i < q.length; i++) if ((q[i - 1][2] && q[i][2]) === front) { x.moveTo(q[i - 1][0], q[i - 1][1]); x.lineTo(q[i][0], q[i][1]); }
          x.stroke();
        }
        x.globalAlpha = 1;
      },
      ring(i, options) { this.line(Array.from({ length: 121 }, (_, n) => g.at(i, n / 60 * Math.PI)), options); },
      // what a satellite at P can see: the part of the Earth above whose horizon it stands (acos(1/r) round the point under
      // it) lightly shaded, and a fainter cone from the satellite to that part's edge. No outline, which would read as an
      // orbit; the shading's edge fades over its last few degrees. The Earth hides what is behind it.
      cover(P, { colour = hot, shade = 0.17, cone = 0.2 } = {}) {
        const far = Math.hypot(...P), n = P.map((v) => v / far), k = Math.hypot(n[0], n[1]) || 1e-9, E = [-n[1] / k, n[0] / k, 0], { r, u, c } = g.ax;
        const N = [n[1] * E[2] - n[2] * E[1], n[2] * E[0] - n[0] * E[2], n[0] * E[1] - n[1] * E[0]], A = Math.acos(1 / far), lim = 1 / EYE, wide = Math.sqrt(1 - lim * lim);
        const to = (v) => { const f = g.R * K / (EYE - v[2]); return [g.ctr[0] + f * v[0], g.ctr[1] - f * v[1]]; }, seen = [n, E, N].map((v) => [dot(v, r), dot(v, u), dot(v, c)]);
        const rim = (a) => Array.from({ length: 72 }, (_, q) => { const t = q * Math.PI / 36, s = Math.sin(a); return [0, 1, 2].map((d) => Math.cos(a) * seen[0][d] + s * (Math.cos(t) * seen[1][d] + Math.sin(t) * seen[2][d])); });
        const trace = (q) => { x.beginPath(); q.forEach((p, i) => x[i ? "lineTo" : "moveTo"](p[0], p[1])); x.closePath(); };
        x.save(); x.fillStyle = colour;
        for (const a of [1, 0.98, 0.96, 0.94, 0.92].map((s) => s * A)) {   // laid over each other: a soft edge
          const edge = rim(a), up = edge.map((v) => v[2] > lim), off = up.findIndex((v, i) => v && !up[(i + 71) % 72]);
          let shape = edge;
          if (off < 0 && !up[0]) { if (seen[0][2] < 0) continue; shape = Array.from({ length: 72 }, (_, q) => [wide * Math.cos(q * Math.PI / 36), wide * Math.sin(q * Math.PI / 36), lim]); }
          else if (off >= 0) {   // the edge this side of the Earth, then along the Earth's own outline back to its start
            shape = []; for (let i = off; up[i % 72] && shape.length < 72; i++) shape.push(edge[i % 72]);
            const turn = (v) => Math.atan2(v[1], v[0]), from = turn(shape[shape.length - 1]), L = (t) => [wide * Math.cos(t), wide * Math.sin(t), lim];
            let gap = (turn(shape[0]) - from + 4 * Math.PI) % (2 * Math.PI);
            if (dot(L(from + gap / 2), seen[0]) < Math.cos(a)) gap -= 2 * Math.PI;
            for (let i = 0; i <= 40; i++) shape.push(L(from + gap * i / 40));
          }
          x.globalAlpha = fade * shade / 5; trace(shape.map(to)); x.fill();
        }
        const s = seen[0].map((v) => v * far), clear = s[2] < EYE - 0.2;
        if (clear) {
          const S = to(s), pts = [S, ...rim(A).map(to)].sort((a, b) => a[0] - b[0] || a[1] - b[1]), half = (list) => list.reduce((h, p) => {
            while (h.length > 1 && (h[h.length - 1][0] - h[h.length - 2][0]) * (p[1] - h[h.length - 2][1]) - (h[h.length - 1][1] - h[h.length - 2][1]) * (p[0] - h[h.length - 2][0]) <= 0) h.pop();
            h.push(p); return h; }, []);
          if (s[2] < 0) { x.beginPath(); x.rect(0, 0, W, H); x.arc(...g.ctr, g.R, 0, 7); x.clip("evenodd"); }   // behind the Earth
          const fill = x.createRadialGradient(...S, 0, ...S, Math.max(...pts.map((p) => Math.hypot(p[0] - S[0], p[1] - S[1]))) || 1), tone = (v) => colour + Math.round(255 * v).toString(16).padStart(2, "0");
          fill.addColorStop(0, tone(cone)); fill.addColorStop(1, tone(cone * 0.4));
          for (let q = 0; q < 40; q++) drawn.push([S[0] + (g.ctr[0] - S[0]) * q / 40, S[1] + (g.ctr[1] - S[1]) * q / 40]);   // labels keep clear of it
          x.globalAlpha = fade; x.fillStyle = fill; trace([...half(pts).slice(0, -1), ...half(pts.reverse()).slice(0, -1)]); x.fill();
        }
        x.restore(); g.covered = { arc: A / RAD, cone: clear };   // read by the checks
      },
      mark(P, label, note, { colour = hot, side = 1 } = {}) {
        const q = g.project(P);
        if (q[2]) marks.push({ x: q[0], y: q[1], label, note, colour, side });
      },
      // The markers, then their labels: each beside, above or below its marker, always clear of every marker and inside
      // the picture, where it hides least of the lines. A label keeps its place until another is clearly better.
      labels() {
        const small = W < 500, F = small ? [14, 12] : [15, 13], h1 = small ? 21 : 24, h2 = small ? 36 : 40, gap = 15, edge = 6, boxes = [];
        x.globalAlpha = fade; x.lineWidth = 2; x.strokeStyle = "#05070d";
        for (const m of marks) { x.fillStyle = m.colour; x.beginPath(); x.arc(m.x, m.y, 5.5, 0, 7); x.fill(); x.stroke(); }
        for (const m of marks) {
          if (!m.label) continue;
          const big = `600 ${F[0]}px ${g.font}`, little = `${F[1]}px ${g.font}`;
          x.font = big; let w = x.measureText(m.label).width; if (m.note) { x.font = little; w = Math.max(w, x.measureText(m.note).width); }
          w += 14; const h = m.note ? h2 : h1, mid = Math.max(edge, Math.min(W - edge - w, m.x - w / 2));
          const spots = { right: [m.x + gap, m.y - h / 2], left: [m.x - gap - w, m.y - h / 2], above: [mid, m.y - gap - h], below: [mid, m.y + gap] };
          let best = null, least = Infinity;
          for (const [name, [l, t]] of Object.entries(spots)) {
            const inside = (px, py, by) => px > l - by && px < l + w + by && py > t - by && py < t + h + by;
            let cost = name === (m.side > 0 ? "right" : "left") ? 0 : name === "right" || name === "left" ? 2 : 3;
            if (l < edge || l + w > W - edge || t < edge || t + h > H - edge) cost += 1000;
            for (const o of marks) if (inside(o.x, o.y, 8)) cost += 500;
            for (const [bl, bt, bw, bh] of boxes) if (l < bl + bw + 4 && bl < l + w + 4 && t < bt + bh + 4 && bt < t + h + 4) cost += 500;
            for (const p of drawn) if (inside(p[0], p[1], 2)) cost += 1;
            if (g.sides.get(m.label) === name) cost -= 6;
            if (cost < least) { least = cost; best = name; }
          }
          g.sides.set(m.label, best);
          const [l, t] = spots[best]; boxes.push([l, t, w, h]);
          x.textAlign = "left"; x.fillStyle = "rgba(5,7,13,.78)"; x.beginPath(); x.rect(l, t, w, h); x.fill();
          x.font = big; x.fillStyle = "#f4f7fb"; x.fillText(m.label, l + 7, t + F[0] + 1);
          if (m.note) { x.font = little; x.fillStyle = "#c3cddb"; x.fillText(m.note, l + 7, t + F[0] + F[1] + 5); }
        }
        x.globalAlpha = 1; g.placed = { marks: marks.map((m) => [m.x, m.y]), boxes, W, H };   // read by the checks
      },
    };
  }

  // A mouse drag turns the globe. Touch is left to the page, so a swipe always scrolls it; a page that asks for it (touch: true)
  // lets a sideways swipe turn the globe, and an upward one still scrolls
  drag(touch) {
    const c = this.canvas; let from = null; if (touch) c.style.touchAction = "pan-y";
    c.addEventListener("pointerdown", (e) => { if ((e.pointerType === "touch" && !touch) || e.button) return; from = [e.clientX, e.clientY, this.cam.lat, this.cam.lon]; this.held = true; c.setPointerCapture(e.pointerId); });
    c.addEventListener("pointermove", (e) => { if (!from) return; this.spin = false;
      this.cam.lon = from[3] - (e.clientX - from[0]) * 0.3; this.cam.lat = Math.max(-80, Math.min(80, from[2] + (e.clientY - from[1]) * 0.3)); this.to.lat = this.to.lon = undefined; });
    for (const end of ["pointerup", "pointercancel"]) c.addEventListener(end, () => { from = null; this.held = false; });
  }

  destroy() {
    this.live = false; cancelAnimationFrame(this.raf); this.watch.disconnect();
    document.removeEventListener("visibilitychange", this.onShow);
    const lose = this.gl.getExtension("WEBGL_lose_context"); if (lose) lose.loseContext();
  }
}
