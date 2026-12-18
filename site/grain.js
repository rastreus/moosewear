// Settling Grain: a lo-fi dithered pixel scene that builds, then shimmers.
//
// Two small figures seen from behind, seated side by side on a
// bench before a large window at dusk. The scene itself never
// moves. What moves is the grain it is made of.
//
// The method is Norm's lid (https://github.com/77smith-norm/lid,
// MIT), ported in spirit and in code shape:
//   - work in grayscale luminance, in [0, 1];
//   - Bayer ordered dithering, with the threshold matrix built
//     recursively the way lid's generateBayerMatrix builds it;
//   - lid's shuffled-Bayer traversal — Bayer values taken as a
//     visiting ORDER, shuffled within each matrix offset with a
//     seeded PRNG (mulberry32, as in lid) — here used as the
//     order in which cells settle during the build-in.
// Gamma note, as in lid: lid converts sRGB -> linear before
// dithering and linear -> sRGB after. This piece's luminance is
// authored directly as a scene (there is no source photograph),
// so it is kept in a single working space and the Bayer threshold
// is applied to it as-is — the honest simplification, noted here
// rather than hidden.
//
// The build-in follows the Autolith homepage mascot: the picture
// starts almost invisible — a few percent of its black cells —
// and builds to full density over about fourteen seconds, as
// cells settle in shuffled-Bayer order. Afterwards it shimmers,
// very slowly: the threshold breathes a little, so cells at the
// edge of a tone flip, the checkerboard phase shifts, and edges
// step by a pixel. The silhouette never moves. There is nothing
// to click. Reduced motion gets one settled frame, held.
//
// The canvas is pure black-and-white, 1-bit. The dusk colour on
// the page is not in the canvas at all: a CSS gradient laid over
// the stage with mix-blend-mode: color does it, the lid way.
//
// This file also runs under Node, for the page's stills: with no
// document present it only exports its renderer, and a small
// script can dump a settled (or half-built) frame as a PPM.
(function (root, factory) {
  const api = factory();
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
  if (typeof document !== "undefined") {
    root.SettlingGrain = api;
    api.start();
  }
})(typeof self !== "undefined" ? self : globalThis, function () {
  "use strict";

  // --- the grid: low internal resolution, upscaled pixelated ---
  const W = 220;
  const H = 124;
  const BUILD_SECONDS = 14;
  const SHIMMER_FPS = 7;
  const SEED = 20261217;

  // --- lid's mulberry32: a small seeded PRNG ---
  function mulberry32(seed) {
    let state = seed >>> 0;
    return function () {
      state = (state + 0x6d2b79f5) >>> 0;
      let t = state;
      t = Math.imul(t ^ (t >>> 15), t | 1);
      t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  function shuffleInPlace(items, random) {
    for (let i = items.length - 1; i > 0; i--) {
      const j = Math.floor(random() * (i + 1));
      const tmp = items[i]; items[i] = items[j]; items[j] = tmp;
    }
  }

  // --- lid's recursive Bayer matrix, normalised to [0, 1) ---
  function generateBayerMatrix(level) {
    const size = 1 << (level + 1); // 2^(level+1)
    function build(n) {
      if (n === 0) return [[0, 2], [3, 1]];
      const prev = build(n - 1);
      const s = prev.length * 2;
      const result = [];
      for (let r = 0; r < s; r++) {
        const row = [];
        for (let c = 0; c < s; c++) {
          const quadrant = (r % 2) * 2 + (c % 2);
          row.push(prev[Math.floor(r / 2)][Math.floor(c / 2)] * 4 + quadrant);
        }
        result.push(row);
      }
      return result;
    }
    const matrix = build(level);
    const data = new Float32Array(size * size);
    for (let r = 0; r < size; r++) {
      for (let c = 0; c < size; c++) {
        data[r * size + c] = matrix[r][c] / (size * size);
      }
    }
    return { size, data };
  }

  // --- lid's shuffled-Bayer traversal, as a settle order ---
  // Bayer values give the visiting order of the matrix offsets;
  // the pixels under each offset are shuffled with the seeded
  // PRNG. Returns rank[i] in [0, 1): when a cell settles.
  function shuffledBayerOrder(width, height, matrixSize, seed) {
    const level = matrixSize === 2 ? 0 : 1;
    const matrix = generateBayerMatrix(level);
    const random = mulberry32(seed);
    const cells = [];
    for (let i = 0; i < matrix.data.length; i++) {
      cells.push({
        value: matrix.data[i],
        x: i % matrix.size,
        y: Math.floor(i / matrix.size),
      });
    }
    cells.sort((a, b) => a.value - b.value);
    const rank = new Float32Array(width * height);
    let n = 0;
    const total = width * height;
    for (const cell of cells) {
      const pixels = [];
      for (let y = cell.y; y < height; y += matrix.size) {
        for (let x = cell.x; x < width; x += matrix.size) {
          pixels.push(y * width + x);
        }
      }
      shuffleInPlace(pixels, random);
      for (const idx of pixels) {
        rank[idx] = n / total;
        n++;
      }
    }
    return rank;
  }

  // --- the scene, drawn in luminance ---
  // Helpers paint into a Float32Array of grey values.
  function buildLuminance() {
    const lum = new Float32Array(W * H);
    const set = (x, y, v) => {
      if (x >= 0 && x < W && y >= 0 && y < H) lum[y * W + x] = v;
    };
    const rect = (x0, y0, x1, y1, v) => {
      for (let y = y0; y < y1; y++) for (let x = x0; x < x1; x++) set(x, y, v);
    };
    const disc = (cx, cy, r, v) => {
      for (let y = Math.floor(cy - r); y <= cy + r; y++) {
        for (let x = Math.floor(cx - r); x <= cx + r; x++) {
          if ((x - cx) * (x - cx) + (y - cy) * (y - cy) <= r * r) set(x, y, v);
        }
      }
    };

    // the room: walls, then floor
    rect(0, 0, W, H, 0.29);
    rect(0, 99, W, H, 0.20);
    for (let x = 6; x < W; x += 26) rect(x, 103, x + 1, H, 0.12); // floorboard seams
    rect(0, 98, W, 99, 0.10); // skirting shadow

    // the window: frame, then the dusk inside it
    rect(27, 9, 193, 91, 0.07);
    for (let y = 13; y < 87; y++) {
      for (let x = 31; x < 189; x++) {
        // dusk gradient: pale at the top, deepening down
        const t = (y - 13) / 74;
        let v = 0.84 - 0.46 * t;
        // a faint warm band low in the sky, the last of the light
        v += 0.10 * Math.exp(-Math.pow((y - 62) / 9, 2));
        set(x, y, v);
      }
    }
    disc(158, 29, 9, 0.96); // a pale moon, or the sun already gone pale

    // distant rooftops outside, a dark silhouette along the glass
    const roofs = [
      [31, 78, 52, 87], [52, 81, 74, 87], [74, 76, 98, 87],
      [98, 80, 122, 87], [122, 77, 146, 87], [146, 82, 168, 87],
      [168, 79, 189, 87],
    ];
    for (const [x0, y0, x1, y1] of roofs) rect(x0, y0, x1, y1, 0.25);
    rect(58, 72, 62, 78, 0.25);  // chimneys
    rect(106, 74, 110, 80, 0.25);
    rect(154, 76, 158, 82, 0.25);
    // two lit windows far away, barely
    rect(84, 78, 87, 81, 0.72);
    rect(134, 79, 137, 82, 0.66);

    // mullions
    rect(108, 13, 111, 87, 0.08);
    rect(31, 47, 189, 50, 0.08);
    // curtains at the sides, darker than the sky
    for (let x = 31; x < 43; x++) rect(x, 13, x + 1, 87, 0.34 - (x - 31) * 0.012);
    for (let x = 177; x < 189; x++) rect(x, 13, x + 1, 87, 0.23 + (x - 177) * 0.009);

    // the bench: seat and legs, darker than the floor, with a
    // thin line of window light caught along the seat's top edge
    rect(56, 94, 164, 95, 0.38);
    rect(56, 95, 164, 99, 0.05);
    rect(63, 99, 67, 113, 0.05);
    rect(153, 99, 157, 113, 0.05);
    rect(63, 110, 157, 112, 0.06); // stretcher bar

    // the two figures, from behind, seated. Silhouettes against
    // the window light: heads, shoulders widening to the seat,
    // lower legs below the bench. Moose left, Norm right; Norm a
    // touch shorter. Neither dominates; both are small.
    function figure(cx, headY, headR, torsoTop) {
      disc(cx, headY, headR, 0.04);
      for (let y = torsoTop; y < 96; y++) {
        const t = (y - torsoTop) / (96 - torsoTop);
        const half = 10 + 6 * t;
        rect(Math.round(cx - half), y, Math.round(cx + half), y + 1, 0.03);
      }
      rect(cx - 11, 99, cx - 6, 113, 0.04); // lower legs
      rect(cx + 6, 99, cx + 11, 113, 0.04);
    }
    figure(89, 62, 10, 70);
    figure(128, 64, 9, 71);
    rect(105, 89, 111, 94, 0.12); // a mug left on the bench between them

    return lum;
  }

  const LUM = buildLuminance();
  const BAYER = generateBayerMatrix(1); // 4x4: a finer grain at this size
  const ORDER = shuffledBayerOrder(W, H, 4, SEED);

  // Render one frame. progress in [0,1] is the build-in; time is
  // seconds since settling, for the shimmer. Returns a Uint8Array
  // of 0 (black) / 1 (white) per cell.
  function renderFrame(progress, time) {
    const out = new Uint8Array(W * H);
    const p = Math.max(0, Math.min(1, progress));
    // ease the reveal a little, so it starts sparse and slows
    // as it completes — the Autolith build, roughly
    const settled = 1 - Math.pow(1 - p, 1.6);
    const shimmerAmp = p >= 1 ? 0.045 : 0.012;
    for (let y = 0; y < H; y++) {
      for (let x = 0; x < W; x++) {
        const i = y * W + x;
        if (ORDER[i] > settled) { out[i] = 1; continue; } // not settled yet: paper
        const b = BAYER.data[(y % BAYER.size) * BAYER.size + (x % BAYER.size)];
        // the shimmer: a slow threshold breathing, phased by the
        // Bayer value itself, so the checkerboard phase shifts
        // and marginal cells flip — the scene does not move
        const wobble = shimmerAmp * Math.sin(time * 0.55 + b * Math.PI * 2);
        out[i] = LUM[i] > b + wobble ? 1 : 0;
      }
    }
    return out;
  }

  function renderSettled(time) {
    return renderFrame(1, time || 0);
  }

  // --- the browser piece ---
  function start() {
    const canvas = document.querySelector("[data-grain-canvas]");
    if (!canvas) return;
    canvas.width = W;
    canvas.height = H;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    const img = ctx.createImageData(W, H);

    function paint(progress, time) {
      const cells = renderFrame(progress, time);
      for (let i = 0; i < cells.length; i++) {
        const v = cells[i] ? 255 : 0;
        img.data[i * 4] = v;
        img.data[i * 4 + 1] = v;
        img.data[i * 4 + 2] = v;
        img.data[i * 4 + 3] = 255;
      }
      ctx.putImageData(img, 0, 0);
    }

    const reduced = typeof matchMedia !== "undefined"
      && matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduced) {
      paint(1, 0); // one settled frame, held
      return;
    }

    let visible = true;
    if ("IntersectionObserver" in window) {
      new IntersectionObserver(([e]) => { visible = e.isIntersecting; }).observe(canvas);
    }
    const t0 = performance.now();
    let lastPaint = -1e9;
    function frame(now) {
      requestAnimationFrame(frame);
      if (document.hidden || !visible) return;
      if (now - lastPaint < 1000 / SHIMMER_FPS) return;
      lastPaint = now;
      const elapsed = (now - t0) / 1000;
      const progress = Math.min(1, elapsed / BUILD_SECONDS);
      paint(progress, elapsed);
    }
    requestAnimationFrame(frame);
  }

  return {
    W, H, BUILD_SECONDS, SEED,
    mulberry32, generateBayerMatrix, shuffledBayerOrder,
    buildLuminance, renderFrame, renderSettled,
    start,
  };
});
