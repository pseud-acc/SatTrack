// A light globe that shows one thing at a time (front page round 7, 27 Dec 2026). WebGL only, no library: the Earth
// (Natural Earth, day and night with NASA's city lights), every object in orbit as a dot, and lines and labels over it.
// The page tells it what to show (show({...})); it turns there by itself.
//
// One rule holds the picture together: dots, paths and the Earth all go through the same projection, and a satellite's
// path is drawn from the same two vectors as its dot (home_worker.js states()), so a dot is always on its line
// (tests/e2e/test_home.py measures it).
const RAD = Math.PI / 180, EYE = 9, K = Math.sqrt(EYE * EYE - 1), TURN = 7.2921159e-5;
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
export const place = (lat, lon, r = 1) => { const a = lat * RAD, o = lon * RAD;
  return [r * Math.cos(a) * Math.cos(o), r * Math.cos(a) * Math.sin(o), r * Math.sin(a)]; };

const DOT_VS = `attribute vec3 p,q;attribute float w;attribute vec4 m;uniform vec3 r,u,c,hot;uniform vec2 ctr,sz;
uniform float R,g,t,dp,fade,year,mode,small;varying vec4 col;
void main(){float a=w*t;vec3 e=p*cos(a)+q*sin(a);vec3 P=vec3(e.x*cos(g)+e.y*sin(g),-e.x*sin(g)+e.y*cos(g),e.z);
vec3 s=vec3(dot(P,r),dot(P,u),dot(P,c)),E=vec3(0,0,${EYE}.),D=s-E;float k=clamp(-dot(E,D)/dot(D,D),0.,1.);
bool hid=!(dot(p,p)>0.)||(k<1.&&length(E+k*D)<.998)||s.z>${EYE}.-.2;
vec3 grey=vec3(.62,.68,.77),blue=vec3(.41,.77,.97),kc=m.x>.5?blue:grey;float A=m.x>.5?.85:.42,S=(m.x>.5?1.7:1.35)*small;
if(mode>.5&&mode<1.5)A*=mix(1.,.28,fade);
if(mode>1.5&&mode<2.5){if(m.y>.5){kc=mix(kc,hot,fade);A=1.;S=mix(S,m.z,fade);}else A*=mix(1.,.16,fade);}
if(mode>2.5){if(m.w>year)hid=true;else if(year-m.w<1.5&&m.w>0.&&fade<.999){kc=vec3(1.);S=3.*small;A=1.;}}
col=vec4(kc,A);gl_PointSize=S*dp;vec2 o=ctr+R*vec2(s.x,-s.y)*${K}/(${EYE}.-s.z);
gl_Position=hid?vec4(9,9,9,1):vec4(o.x/sz.x*2.-1.,1.-o.y/sz.y*2.,0,1);}`;
const DOT_FS = `precision mediump float;varying vec4 col;void main(){float d=length(gl_PointCoord-.5);if(d>.5)discard;
gl_FragColor=vec4(col.rgb*col.a,col.a)*smoothstep(.5,.3,d);}`;
const EARTH_VS = `attribute vec2 a;void main(){gl_Position=vec4(a,0,1);}`;
const EARTH_FS = `precision highp float;uniform vec3 r,u,c,sun;uniform vec2 ctr,sz;uniform float R,dp,lit;uniform sampler2D day,night;
void main(){vec2 s=(vec2(gl_FragCoord.x,sz.y*dp-gl_FragCoord.y)/dp-ctr)/R;s.y=-s.y;vec3 D=vec3(s/${K},-1.),E=vec3(0,0,${EYE}.);
float A=dot(D,D),B=dot(E,D),Q=B*B-A*(${EYE * EYE - 1}.),b=length(E-B/A*D);
if(Q<0.){gl_FragColor=vec4(.25,.55,.95,1.)*exp(-(b-1.)*26.)*.55;return;}
vec3 h=E+D*(-B-sqrt(Q))/A,e=h.x*r+h.y*u+h.z*c;vec2 t=vec2(atan(e.y,e.x)/6.2831853+.5,.5-asin(clamp(e.z,-1.,1.))/3.14159265);
vec3 q=pow(texture2D(day,t).rgb,vec3(1.1));float l=smoothstep(-.15,.35,dot(e,sun));q*=mix(.3,.78,l);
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

export class StoryGlobe {
  // canvas: the globe; over: lines and labels; frame(): {x, y, r} in px, where the Earth sits and its radius
  constructor(canvas, over, { earth, lights, frame, font }) {
    this.canvas = canvas; this.over = over; this.frame = frame; this.font = font;
    const gl = this.gl = canvas.getContext("webgl", { alpha: false, antialias: true, powerPreference: "low-power" });
    if (!gl) throw new Error("no WebGL");
    this.ctx = over.getContext("2d");
    this.cam = { lat: 20, lon: 20, zoom: 1 }; this.to = { ...this.cam }; this.spin = true;
    this.scene = { mode: 0 }; this.since = performance.now(); this.still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    this.data = null; this.frames = 0; this.live = true; this.seen = true; this.last = 0;
    this.build();
    this.pictures = Promise.all([this.picture(earth, "day"), this.picture(lights, "night").catch(() => null)]);
    canvas.addEventListener("webglcontextlost", (e) => e.preventDefault());
    canvas.addEventListener("webglcontextrestored", () => { this.build(); this.upload(); });
    this.watch = new IntersectionObserver((es) => { this.seen = es[es.length - 1].isIntersecting; this.wake(); });
    this.watch.observe(canvas);
    this.onShow = () => this.wake();
    document.addEventListener("visibilitychange", this.onShow);
    this.drag();
  }

  build() {
    const gl = this.gl;
    this.dots = program(gl, DOT_VS, DOT_FS); this.earth = program(gl, EARTH_VS, EARTH_FS);
    this.quad = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, this.quad);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    this.stateBuf = gl.createBuffer(); this.markBuf = gl.createBuffer(); this.tex = {};
    for (const [name, img] of Object.entries(this.images || {})) this.texture(name, img);
  }

  async picture(url, name) {
    const img = new Image();
    img.src = url; await img.decode();
    (this.images = this.images || {})[name] = img;
    this.texture(name, img);
  }

  texture(name, img) {
    const gl = this.gl, t = this.tex[name] = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, t);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, img);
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

  marks() {   // per dot: working, picked out by the story, its size when picked, launch year
    if (!this.data) return;
    const { count, flags, years } = this.data, pick = flags[this.scene.flag], size = this.scene.size || 4, m = new Float32Array(4 * count);
    for (let i = 0; i < count; i++) { m[4 * i] = flags.working[i]; m[4 * i + 1] = pick ? pick[i] : 0; m[4 * i + 2] = size; m[4 * i + 3] = years[i]; }
    const gl = this.gl;
    gl.bindBuffer(gl.ARRAY_BUFFER, this.markBuf); gl.bufferData(gl.ARRAY_BUFFER, m, gl.DYNAMIC_DRAW);
  }

  // scene: {mode: 0 all · 1 dimmed · 2 picked out by `flag` · 3 year by year, hot: "#rrggbb", view: {lat, lon, zoom} or a
  // function giving it, spin, draw(pen)}
  show(scene) {
    this.scene = scene; this.since = performance.now(); this.spin = !!scene.spin; this.marks();
    const v = (typeof scene.view === "function" ? scene.view(this) : scene.view) || {};
    this.to = { lat: v.lat ?? 22, lon: v.lon, zoom: v.zoom || 1 };
    this.wake();
  }

  get seconds() { return this.data ? (Date.now() - this.data.when) / 1000 : 0; }
  get gmst() { return (this.data ? this.data.gmst : 0) + this.seconds * TURN; }
  // the satellite in row i, Earth-fixed, `ahead` radians along its path from where it is now
  at(i, ahead = 0) {
    const s = this.data.states, o = 7 * i, a = s[o + 6] * this.seconds + ahead, c = Math.cos(a), n = Math.sin(a), g = this.gmst;
    const x = s[o] * c + s[o + 3] * n, y = s[o + 1] * c + s[o + 4] * n, z = s[o + 2] * c + s[o + 5] * n;
    return [x * Math.cos(g) + y * Math.sin(g), -x * Math.sin(g) + y * Math.cos(g), z];
  }
  under(i) { const p = this.at(i), r = Math.hypot(...p); return { lat: Math.asin(p[2] / r) / RAD, lon: Math.atan2(p[1], p[0]) / RAD }; }

  axes() {
    const a = this.cam.lat * RAD, o = this.cam.lon * RAD;
    return { c: place(this.cam.lat, this.cam.lon), r: [-Math.sin(o), Math.cos(o), 0],
             u: [-Math.sin(a) * Math.cos(o), -Math.sin(a) * Math.sin(o), Math.cos(a)] };
  }

  // Earth-fixed point -> [x, y, in view]
  project(P) {
    const { r, u, c } = this.ax, s = [dot(P, r), dot(P, u), dot(P, c)], D = [s[0], s[1], s[2] - EYE];
    const k = Math.max(0, Math.min(1, EYE * (EYE - s[2]) / dot(D, D))), near = Math.hypot(k * D[0], k * D[1], EYE + k * D[2]);
    const f = this.R * K / (EYE - s[2]);
    return [this.ctr[0] + f * s[0], this.ctr[1] - f * s[1], !(k < 1 && near < 0.997) && s[2] < EYE - 0.2];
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
    if (!this.held) {
      if (to.lat !== undefined) cam.lat += (to.lat - cam.lat) * ease;
      if (to.lon !== undefined) cam.lon += (((to.lon - cam.lon + 540) % 360 + 360) % 360 - 180) * ease;
      if (this.spin && !this.still) cam.lon += dt * 3;
    }
    cam.zoom += (to.zoom - cam.zoom) * ease;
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
      gl.uniform3fv(p.u("sun"), sunAt(Date.now(), this.data ? this.gmst : 0));
      const a = gl.getAttribLocation(p, "a");
      gl.bindBuffer(gl.ARRAY_BUFFER, this.quad); gl.enableVertexAttribArray(a); gl.vertexAttribPointer(a, 2, gl.FLOAT, false, 0, 0);
      gl.drawArrays(gl.TRIANGLES, 0, 3); gl.disableVertexAttribArray(a);
    }
    if (this.data) {
      const p = this.dots, hot = S.hot || "#ffffff"; use(p);
      gl.uniform1f(p.u("g"), this.gmst); gl.uniform1f(p.u("t"), this.seconds); gl.uniform1f(p.u("fade"), S.years ? (this.year < S.years[1] ? fade * 0.99 : 1) : fade);
      gl.uniform1f(p.u("mode"), S.mode || 0); gl.uniform1f(p.u("year"), this.year); gl.uniform1f(p.u("small"), f.small || 1);
      gl.uniform3f(p.u("hot"), ...[1, 3, 5].map((i) => parseInt(hot.slice(i, i + 2), 16) / 255));
      const set = (name, n, stride, off) => { const a = gl.getAttribLocation(p, name); gl.enableVertexAttribArray(a); gl.vertexAttribPointer(a, n, gl.FLOAT, false, stride, off); return a; };
      gl.bindBuffer(gl.ARRAY_BUFFER, this.stateBuf); const on = [set("p", 3, 28, 0), set("q", 3, 28, 12), set("w", 1, 28, 24)];
      gl.bindBuffer(gl.ARRAY_BUFFER, this.markBuf); on.push(set("m", 4, 16, 0));
      gl.drawArrays(gl.POINTS, 0, this.data.count); on.forEach((a) => gl.disableVertexAttribArray(a));
    }
    const x = this.ctx; x.setTransform(dp, 0, 0, dp, 0, 0); x.clearRect(0, 0, W, H);
    if (S.draw && this.data) S.draw(this.pen(x, W, H, fade));
  }

  pen(x, W, H, fade) {
    const g = this, hot = this.scene.hot || "#ffffff";
    return {
      globe: g, fade, hot, W, H, x,
      // a line through Earth-fixed points; the part behind the Earth fainter (behind: its share of the strength)
      line(points, { colour = hot, width = 1.5, strength = 1, behind = 0.13 } = {}) {
        const q = points.map((P) => g.project(P)); x.strokeStyle = colour; x.lineWidth = width;
        for (const front of [true, false]) {
          if (!front && !behind) continue;
          x.globalAlpha = fade * strength * (front ? 1 : behind); x.beginPath();
          for (let i = 1; i < q.length; i++) if ((q[i - 1][2] && q[i][2]) === front) { x.moveTo(q[i - 1][0], q[i - 1][1]); x.lineTo(q[i][0], q[i][1]); }
          x.stroke();
        }
        x.globalAlpha = 1;
      },
      ring(i, options) { this.line(Array.from({ length: 121 }, (_, n) => g.at(i, n / 60 * Math.PI)), options); },
      mark(P, label, note, { colour = hot, side = 1 } = {}) {
        const q = g.project(P);
        if (!q[2]) return;
        x.globalAlpha = fade; x.fillStyle = colour; x.beginPath(); x.arc(q[0], q[1], 5.5, 0, 7); x.fill(); x.lineWidth = 2; x.strokeStyle = "#05070d"; x.stroke();
        if (label) {
          const big = `600 15px ${g.font}`, small = `13px ${g.font}`;
          x.font = big; let w = x.measureText(label).width; if (note) { x.font = small; w = Math.max(w, x.measureText(note).width); }
          if (side > 0 ? q[0] + 14 + w > W - 10 : q[0] - 14 - w < 10) side = -side;
          let left = side > 0 ? q[0] + 14 : q[0] - 14 - w; left = Math.max(10, Math.min(W - 10 - w, left));
          x.textAlign = "left"; x.fillStyle = "rgba(5,7,13,.78)"; x.beginPath();
          x.rect(left - 6, q[1] - 15, w + 12, note ? 40 : 24); x.fill();
          x.font = big; x.fillStyle = "#f4f7fb"; x.fillText(label, left, q[1] + 2);
          if (note) { x.font = small; x.fillStyle = "#c3cddb"; x.fillText(note, left, q[1] + 19); }
        }
        x.globalAlpha = 1;
      },
    };
  }

  // A mouse drag turns the globe. Touch is left to the page, so a swipe always scrolls it
  drag() {
    const c = this.canvas; let from = null;
    c.addEventListener("pointerdown", (e) => { if (e.pointerType === "touch" || e.button) return; from = [e.clientX, e.clientY, this.cam.lat, this.cam.lon]; this.held = true; c.setPointerCapture(e.pointerId); });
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
