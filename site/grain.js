// Settling Grain: a lo-fi dithered pixel scene that builds, then shimmers.
//
// Two figures seated side by side on a bench before a large
// window at dusk, facing the room: Moose on the left — a round
// cream plush body, one pale oval face, bead eyes, a small
// smile, pink blush worn as a mid-tone — and Norm on the right,
// a smooth white dome with very large sparkle eyes, a wavy
// mouth, and his antenna ending in a small gold ball. They sit
// still, and quietly. The scene itself never moves. What moves
// is the grain it is made of.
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
// The figures are code, like the rest of the scene: hand-built
// shapes in luminance, inked by the same 1-bit Bayer pipeline.
// No raster images are embedded, and no tone is grey on the
// canvas — every mid-tone below is a density of black cells.
//
// The build-in follows the Autolith homepage mascot: the picture
// starts almost invisible — a few percent of its black cells —
// and builds to full density over about fourteen seconds, as
// cells settle in shuffled-Bayer order. Afterwards it shimmers,
// very slowly: the threshold breathes a little, so cells at the
// edge of a tone flip, the checkerboard phase shifts, and edges
// step by a pixel. The figures never move. There is nothing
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
  const W = 320;
  const H = 180;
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
      x = Math.round(x); y = Math.round(y);
      if (x >= 0 && x < W && y >= 0 && y < H) lum[y * W + x] = v;
    };
    const get = (x, y) => lum[y * W + x];
    const rect = (x0, y0, x1, y1, v) => {
      for (let y = y0; y < y1; y++) for (let x = x0; x < x1; x++) set(x, y, v);
    };
    const disc = (cx, cy, r, v) => ellipse(cx, cy, r, r, v);
    const ellipse = (cx, cy, rx, ry, v) => {
      for (let y = Math.floor(cy - ry - 1); y <= cy + ry + 1; y++) {
        for (let x = Math.floor(cx - rx - 1); x <= cx + rx + 1; x++) {
          const d = ((x - cx) / rx) * ((x - cx) / rx)
                  + ((y - cy) / ry) * ((y - cy) / ry);
          if (d <= 1) set(x, y, v);
        }
      }
    };
    // an ellipse's normalised distance at a point (for outlines/fur)
    const edist = (cx, cy, rx, ry, x, y) =>
      Math.sqrt(((x - cx) / rx) * ((x - cx) / rx)
              + ((y - cy) / ry) * ((y - cy) / ry));
    const rellipse = (cx, cy, rx, ry, deg, v) => {
      const a = (deg * Math.PI) / 180, ca = Math.cos(a), sa = Math.sin(a);
      const R = Math.max(rx, ry) + 2;
      for (let y = Math.floor(cy - R); y <= cy + R; y++) {
        for (let x = Math.floor(cx - R); x <= cx + R; x++) {
          const dx = x - cx, dy = y - cy;
          const u = (dx * ca + dy * sa) / rx, w = (-dx * sa + dy * ca) / ry;
          if (u * u + w * w <= 1) set(x, y, v);
        }
      }
    };
    const line = (x0, y0, x1, y1, v) => {
      const n = Math.max(Math.abs(x1 - x0), Math.abs(y1 - y0), 1);
      for (let i = 0; i <= n; i++) {
        set(x0 + ((x1 - x0) * i) / n, y0 + ((y1 - y0) * i) / n, v);
        set(x0 + ((x1 - x0) * i) / n + 1, y0 + ((y1 - y0) * i) / n, v);
      }
    };
    // deterministic hash in [0,1), for fur flecks
    const hash = (x, y) => {
      let n = (x * 374761393 + y * 668265263) | 0;
      n = Math.imul(n ^ (n >>> 13), 1274126177);
      return ((n ^ (n >>> 16)) >>> 0) / 4294967296;
    };

    // the room: walls, then floor — kept dim, so the figures carry it
    rect(0, 0, W, H, 0.24);
    rect(0, 146, W, H, 0.20);
    for (let x = 8; x < W; x += 34) rect(x, 150, x + 1, H, 0.11); // floorboard seams
    rect(0, 145, W, 146, 0.10); // skirting shadow

    // the window: frame, then the dusk inside it
    rect(36, 10, 284, 122, 0.07);
    for (let y = 15; y < 117; y++) {
      for (let x = 41; x < 279; x++) {
        const t = (y - 15) / 102;
        let v = 0.64 - 0.32 * t; // pale at the top, deepening down
        v += 0.08 * Math.exp(-Math.pow((y - 88) / 10, 2)); // last of the light, low
        set(x, y, v);
      }
    }
    disc(240, 34, 10, 0.92); // a pale moon

    // distant rooftops outside, a dark silhouette along the glass
    const roofs = [
      [41, 104, 74, 117], [74, 108, 108, 117], [108, 102, 142, 117],
      [142, 107, 176, 117], [176, 103, 210, 117], [210, 108, 244, 117],
      [244, 105, 279, 117],
    ];
    for (const [x0, y0, x1, y1] of roofs) rect(x0, y0, x1, y1, 0.20);
    rect(84, 98, 89, 104, 0.20); // chimneys
    rect(156, 100, 161, 107, 0.20);
    rect(222, 102, 227, 108, 0.20);
    rect(122, 106, 126, 110, 0.60); // two lit windows far away, barely
    rect(196, 107, 200, 111, 0.55);

    // mullions
    rect(158, 15, 162, 117, 0.08);
    rect(41, 64, 279, 67, 0.08);
    // curtains at the sides, darker than the sky
    for (let x = 41; x < 54; x++) rect(x, 15, x + 1, 117, 0.27 + (x - 41) * 0.008);
    for (let x = 266; x < 279; x++) rect(x, 15, x + 1, 117, 0.36 - (x - 266) * 0.008);

    // the bench: a back slat, the seat, legs — darker than the floor,
    // a thin line of window light along the seat's top edge
    rect(52, 126, 268, 130, 0.10); // back slat, seen at the sides
    rect(52, 135, 268, 136, 0.34); // light line
    rect(52, 136, 268, 142, 0.07); // seat plank
    rect(60, 142, 66, 166, 0.07);  // bench legs
    rect(254, 142, 260, 166, 0.07);
    rect(60, 158, 260, 160, 0.09); // stretcher bar

    // soft shadow pooled under the bench
    ellipse(160, 168, 105, 5, 0.12);

    // ---------- Moose (left) ----------
    // A round one-piece cream plush body: no neck, no ears,
    // nothing on his head. Fluffy edge, mitten hands, short legs.
    const MX = 118;
    (function moose() {
      // arms first, so the body tucks over their inner halves
      rellipse(MX - 41, 114, 7, 18, 12, 0.14);
      rellipse(MX + 41, 114, 7, 18, -12, 0.14);
      rellipse(MX - 41, 114, 6, 17, 12, 0.78);
      rellipse(MX + 41, 114, 6, 17, -12, 0.78);
      disc(MX - 43, 131, 6, 0.78); // mitten hands
      disc(MX + 43, 131, 6, 0.78);
      // body: a dark keyline first, then the cream
      ellipse(MX, 99, 39.5, 41.5, 0.13);
      ellipse(MX, 99, 38, 40, 0.80);
      // fluff: flecks of shade at the rim, a few stray hairs of it
      for (let y = 55; y < 142; y++) {
        for (let x = MX - 42; x < MX + 42; x++) {
          const d = edist(MX, 99, 38, 40, x, y);
          if (d > 0.90 && d <= 1.0 && hash(x, y) < 0.38) set(x, y, 0.66);
          if (d > 1.0 && d <= 1.07 && hash(x, y) < 0.30) set(x, y, 0.70);
        }
      }
      // the face: one large pale oval filling the front of the head
      ellipse(MX, 91, 29, 22, 0.97);
      for (let y = 67; y < 115; y++) { // its soft lower edge of shade
        for (let x = MX - 30; x < MX + 30; x++) {
          const d = edist(MX, 91, 29, 22, x, y);
          if (d > 0.93 && d <= 1.0 && get(x, y) > 0.9) set(x, y, 0.90);
        }
      }
      // blush: a mid-tone patch on each cheek, below the eyes —
      // in 1-bit it can only be a denser patch of grain
      ellipse(MX - 20, 100, 7, 4, 0.52);
      ellipse(MX + 20, 100, 7, 4, 0.52);
      // eyes: large round glossy black beads, wide apart
      disc(MX - 14, 89, 4, 0.0);
      disc(MX + 14, 89, 4, 0.0);
      set(MX - 13, 88, 1.0); // the gloss, one white cell in each bead
      set(MX + 15, 88, 1.0);
      // the smile: a small gentle curve
      for (let dx = -5; dx <= 5; dx++) {
        const y = 101 + Math.round(2.2 * (1 - (dx / 5) * (dx / 5)));
        set(MX + dx, y, 0.05);
      }
      set(MX, 104, 0.05);
      // short legs and feet, hanging from the seat
      rect(MX - 20, 140, MX - 9, 156, 0.78);
      rect(MX + 9, 140, MX + 20, 156, 0.78);
      ellipse(MX - 15, 158, 10, 4, 0.78);
      ellipse(MX + 15, 158, 10, 4, 0.78);
    })();

    // ---------- Norm (right) ----------
    // A smooth white dome, a little shorter and rounder than
    // Moose, with very large sparkle eyes, a small wavy mouth,
    // flipper arms, and the antenna with its gold ball.
    const NX = 206;
    (function norm() {
      // the antenna: a thin curve off the top of the dome,
      // ending in a small ball (gold, so a mid-tone here)
      for (let i = 0; i <= 40; i++) {
        const t = i / 40;
        const x = (1 - t) * (1 - t) * (NX - 6) + 2 * (1 - t) * t * (NX - 14) + t * t * (NX + 9);
        const y = (1 - t) * (1 - t) * 68 + 2 * (1 - t) * t * 40 + t * t * 45;
        set(x, y - 1, 0.08); set(x, y, 0.08); set(x, y + 1, 0.08);
      }
      disc(NX + 11, 46, 7, 0.10); // the ball, ringed so it holds against the sky
      disc(NX + 11, 46, 5, 0.50);
      set(NX + 10, 44, 1.0); // one bright cell on the ball
      // flippers first, tucked under the dome's edge — the left
      // one resting down, the right one raised a little, as in
      // his portrait
      rellipse(NX - 42, 119, 13, 5.5, -28, 0.16);
      rellipse(NX + 42, 119, 13, 5.5, -28, 0.16);
      rellipse(NX - 42, 119, 12, 4.5, -28, 0.92);
      rellipse(NX + 42, 119, 12, 4.5, -28, 0.92);
      // the dome: keyline, then the near-white smooth body
      ellipse(NX, 103, 40.5, 35.5, 0.16);
      ellipse(NX, 103, 39, 34, 0.95);
      // eyes: very large black ovals, each with its star sparkle
      for (const s of [-1, 1]) {
        const ex = NX + s * 15;
        ellipse(ex, 97, 6.5, 10.5, 0.0);
        // the sparkle: a small white four-point star left uninked
        const sx = ex + 2, sy = 100;
        set(sx, sy, 1.0); set(sx - 1, sy, 1.0); set(sx + 1, sy, 1.0);
        set(sx, sy - 1, 1.0); set(sx, sy + 1, 1.0); set(sx, sy - 2, 1.0);
        set(sx, sy + 2, 1.0);
      }
      // the mouth: a small wavy "ω", two dips and a rise
      for (let ph = 0; ph <= 12; ph++) {
        const y = 111 + Math.round(1.5 - 1.5 * Math.cos((4 * Math.PI * ph) / 12));
        set(NX - 6 + ph, y, 0.05);
      }
      // short legs and small feet under the seat
      rect(NX - 17, 140, NX - 8, 155, 0.93);
      rect(NX + 8, 140, NX + 17, 155, 0.93);
      ellipse(NX - 13, 157, 8, 3.5, 0.93);
      ellipse(NX + 13, 157, 8, 3.5, 0.93);
    })();

    // the seat's front edge, catching the window light — drawn
    // last, across the figures' laps, so the sitting reads
    rect(52, 142, 268, 144, 0.30);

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
