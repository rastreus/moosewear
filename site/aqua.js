// Aqua Splash: a pearl-holographic Miami dreamscape, drawn live.
// A WebGL fragment shader paints the hero — aqua sky, a pale sun,
// deco towers, pearl spheres on the water, and one small figure
// standing in the shallows, matter-of-fact. Scene photographs get a
// holographic foil that follows the pointer. Everything stills
// itself for reduced motion, and a no-WebGL page keeps its CSS sky.
(() => {
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;

  // --- holographic foil + reveal for the scene photographs ---
  for (const fig of document.querySelectorAll("[data-aqua-fig]")) {
    if (!reduced && matchMedia("(hover: hover) and (pointer: fine)").matches) {
      fig.addEventListener("pointermove", (e) => {
        const r = fig.getBoundingClientRect();
        fig.style.setProperty("--hx", `${((e.clientX - r.left) / r.width) * 100}%`);
        fig.style.setProperty("--hy", `${((e.clientY - r.top) / r.height) * 100}%`);
      });
      fig.addEventListener("pointerleave", () => {
        fig.style.setProperty("--hx", "50%");
        fig.style.setProperty("--hy", "50%");
      });
    }
  }
  const scenes = document.querySelectorAll("[data-aqua-scene]");
  if (scenes.length && "IntersectionObserver" in window && !reduced) {
    const io = new IntersectionObserver((entries) => {
      for (const e of entries) {
        if (e.isIntersecting) {
          e.target.classList.add("is-inview");
          io.unobserve(e.target);
        }
      }
    }, { threshold: 0.2 });
    scenes.forEach((s) => { s.classList.add("aqua-armed"); io.observe(s); });
  } else {
    scenes.forEach((s) => s.classList.add("is-inview"));
  }

  // --- the shader hero ---
  const canvas = document.querySelector("[data-aqua-canvas]");
  if (!canvas) return;
  const gl = canvas.getContext("webgl", { antialias: false, alpha: false });
  if (!gl) return; // the CSS gradient behind the canvas stays the sky

  const VERT = `
attribute vec2 a_pos;
void main() { gl_Position = vec4(a_pos, 0.0, 1.0); }`;

  const FRAG = `
precision highp float;
uniform vec2 u_res;
uniform float u_time;
uniform vec2 u_pointer;

vec3 hsv(float h, float s, float v) {
  vec3 k = clamp(abs(mod(h * 6.0 + vec3(0.0, 4.0, 2.0), 6.0) - 3.0) - 1.0, 0.0, 1.0);
  return v * mix(vec3(1.0), k, s);
}
float hash(float n) { return fract(sin(n * 127.1) * 43758.5453); }
float sdCircle(vec2 p, vec2 c, float r) { return length(p - c) - r; }
float sdSeg(vec2 p, vec2 a, vec2 b) {
  vec2 pa = p - a, ba = b - a;
  float h = clamp(dot(pa, ba) / dot(ba, ba), 0.0, 1.0);
  return length(pa - ba * h);
}

// A row of deco towers: domed tops, heights hashed per segment.
float skyline(vec2 p, float seed, float segW, float base, float hMin, float hMax) {
  float seg = floor(p.x / segW);
  float lx = fract(p.x / segW) - 0.5;
  float h = mix(hMin, hMax, hash(seg * 3.7 + seed));
  float half_w = 0.30 + 0.14 * hash(seg * 9.3 + seed);
  float dome = 0.05 * cos(clamp(lx / half_w, -1.0, 1.0) * 1.5707);
  float top = base + h + dome * step(abs(lx), half_w);
  float inTower = step(abs(lx), half_w) * step(p.y, top) * step(base, p.y);
  float sheen = inTower * smoothstep(0.05, 0.0, abs(lx)) * 0.10;
  return inTower + sheen;
}

void main() {
  vec2 uv = gl_FragCoord.xy / u_res;
  float aspect = u_res.x / u_res.y;
  vec2 p = vec2((uv.x * 2.0 - 1.0) * aspect, uv.y * 2.0 - 1.0);
  float t = u_time;
  float horizon = -0.06;

  // sky: pearl at the horizon rising into aqua
  vec3 sky = mix(vec3(0.99, 0.95, 0.88), vec3(0.45, 0.83, 0.78), smoothstep(-0.06, 0.75, p.y));
  sky = mix(sky, vec3(0.25, 0.72, 0.68), smoothstep(0.55, 1.05, p.y));
  vec3 col = sky;

  // holographic arcs, drifting slowly
  vec2 sunC = vec2(0.62 * aspect, 0.42);
  float sd = length(p - sunC);
  float arc = sin(sd * 22.0 - t * 0.35) * 0.5 + 0.5;
  float arcBand = smoothstep(0.95, 0.65, sd) * smoothstep(0.30, 0.62, sd);
  col += hsv(fract(0.45 + sd * 0.35 + t * 0.01), 0.45, 1.0) * arc * arcBand * 0.10;

  // the pale sun and its glow
  col += vec3(1.0, 0.93, 0.78) * smoothstep(0.75, 0.0, sd) * 0.22;
  float sunDisc = smoothstep(0.012, -0.012, sdCircle(p, sunC, 0.30));
  col = mix(col, vec3(1.0, 0.97, 0.90), sunDisc * 0.92);

  // deco skylines, two depths, a breath of pointer parallax
  float par = u_pointer.x * 0.012;
  float far = skyline(p + vec2(par, 0.0), 1.0, 0.46, horizon, 0.10, 0.34);
  col = mix(col, vec3(0.78, 0.92, 0.89), clamp(far, 0.0, 1.0) * 0.75);
  float near = skyline(p + vec2(par * 2.0, 0.0), 7.0, 0.62, horizon, 0.16, 0.52);
  vec3 towerCol = mix(vec3(0.99, 0.97, 0.93), vec3(0.85, 0.94, 0.92), clamp((p.y - horizon) * 1.4, 0.0, 1.0));
  col = mix(col, towerCol, clamp(near, 0.0, 1.0));
  col += vec3(1.0, 0.85, 0.9) * max(near - 1.0, 0.0) * 2.0; // centre sheen

  // the water
  if (p.y < horizon) {
    float depth = (horizon - p.y) / (1.0 + horizon);
    vec3 water = mix(vec3(0.62, 0.90, 0.86), vec3(0.16, 0.62, 0.62), pow(depth, 0.7));
    float w1 = sin(p.x * 26.0 + t * 1.1 + sin(p.y * 40.0 + t * 0.7) * 1.4);
    float w2 = sin(p.x * 57.0 - t * 1.7 + p.y * 90.0);
    float sparkle = smoothstep(0.96, 1.0, w1 * w2) * 0.5;
    float glitter = exp(-abs(p.x - sunC.x) * 2.4) * smoothstep(0.75, 1.0, sin(p.y * 120.0 + w1 * 3.0 + t * 2.0)) * 0.35;
    vec3 sheenHue = hsv(fract(0.48 + p.x * 0.05 + t * 0.008 + u_pointer.x * 0.03), 0.35, 1.0);
    col = water + vec3(1.0, 0.98, 0.9) * (sparkle + glitter) + sheenHue * 0.05;
    col = mix(col, vec3(0.99, 0.96, 0.90), smoothstep(0.012, -0.012, abs(p.y - horizon)) * 0.5);
  }

  // pearl spheres resting on the water
  for (int i = 0; i < 3; i++) {
    float fi = float(i);
    vec2 c = vec2((fi - 1.0) * 0.85 * aspect * 0.55 + 0.18, horizon - 0.02 + sin(t * 0.8 + fi * 2.1) * 0.008);
    float r = 0.085 - fi * 0.016;
    float d = sdCircle(p, c, r);
    float disc = smoothstep(0.006, -0.006, d);
    vec2 n = (p - c) / max(r, 0.001);
    float shade = 0.82 + 0.30 * clamp(dot(n, normalize(vec2(0.5, 0.8))), 0.0, 1.0);
    vec3 pearl = vec3(0.99, 0.97, 0.95) * shade + hsv(fract(0.85 + n.x * 0.22 + n.y * 0.13), 0.30, 1.0) * 0.13;
    float refl = smoothstep(0.010, -0.010, sdCircle(vec2(p.x + sin(p.y * 90.0 + t * 2.0) * 0.006, p.y), vec2(c.x, 2.0 * horizon - c.y - 0.015), r * 0.9));
    col = mix(col, pearl * 0.92, refl * 0.30 * step(p.y, horizon));
    col = mix(col, pearl, disc);
  }

  // one small figure in the shallows, left of centre, just there
  vec2 fp = vec2(-0.52 * aspect, horizon);
  float bob = sin(t * 0.9) * 0.004;
  float body = sdSeg(p, fp + vec2(0.0, -0.02 + bob), fp + vec2(0.0, 0.115 + bob)) - 0.030;
  float head = sdCircle(p, fp + vec2(0.0, 0.155 + bob), 0.026);
  float fig = smoothstep(0.004, -0.004, min(body, head));
  float figRefl = smoothstep(0.006, -0.006, min(
    sdSeg(vec2(p.x + sin(p.y * 80.0 + t * 2.2) * 0.005, p.y), fp + vec2(0.0, -0.135 - bob), fp + vec2(0.0, -0.02 - bob)) - 0.030,
    sdCircle(vec2(p.x, p.y), fp + vec2(0.0, -0.175 - bob), 0.026)));
  vec3 figCol = vec3(0.10, 0.36, 0.36);
  col = mix(col, figCol * 1.25, figRefl * 0.35 * step(p.y, horizon));
  col = mix(col, figCol, fig);

  // a soft pearl vignette
  col *= 1.0 - 0.10 * pow(length(p * vec2(0.55, 0.75)), 2.2);
  gl_FragColor = vec4(col, 1.0);
}`;

  function compile(type, src) {
    const sh = gl.createShader(type);
    gl.shaderSource(sh, src);
    gl.compileShader(sh);
    if (!gl.getShaderParameter(sh, gl.COMPILE_STATUS)) {
      console.warn("aqua shader:", gl.getShaderInfoLog(sh));
      return null;
    }
    return sh;
  }
  const vs = compile(gl.VERTEX_SHADER, VERT);
  const fs = compile(gl.FRAGMENT_SHADER, FRAG);
  if (!vs || !fs) { canvas.style.display = "none"; return; }
  const prog = gl.createProgram();
  gl.attachShader(prog, vs);
  gl.attachShader(prog, fs);
  gl.linkProgram(prog);
  if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) {
    canvas.style.display = "none";
    return;
  }
  gl.useProgram(prog);

  const buf = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, buf);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  const loc = gl.getAttribLocation(prog, "a_pos");
  gl.enableVertexAttribArray(loc);
  gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
  const uRes = gl.getUniformLocation(prog, "u_res");
  const uTime = gl.getUniformLocation(prog, "u_time");
  const uPointer = gl.getUniformLocation(prog, "u_pointer");

  const pointer = { x: 0, y: 0, tx: 0, ty: 0 };
  if (!reduced && matchMedia("(hover: hover) and (pointer: fine)").matches) {
    addEventListener("pointermove", (e) => {
      pointer.tx = (e.clientX / innerWidth) * 2 - 1;
      pointer.ty = (e.clientY / innerHeight) * 2 - 1;
    }, { passive: true });
  }

  let visible = true;
  if ("IntersectionObserver" in window) {
    new IntersectionObserver(([e]) => { visible = e.isIntersecting; }).observe(canvas);
  }
  function resize() {
    const dpr = Math.min(devicePixelRatio || 1, 2);
    const w = Math.round(canvas.clientWidth * dpr);
    const h = Math.round(canvas.clientHeight * dpr);
    if (canvas.width !== w || canvas.height !== h) {
      canvas.width = w;
      canvas.height = h;
      gl.viewport(0, 0, w, h);
    }
  }
  const start = performance.now();
  function frame(now) {
    resize();
    pointer.x += (pointer.tx - pointer.x) * 0.04;
    pointer.y += (pointer.ty - pointer.y) * 0.04;
    gl.uniform2f(uRes, canvas.width, canvas.height);
    gl.uniform1f(uTime, reduced ? 6.0 : (now - start) / 1000);
    gl.uniform2f(uPointer, pointer.x, pointer.y);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
    if (!reduced && visible && !document.hidden) requestAnimationFrame(frame);
    else if (!reduced) requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
})();
