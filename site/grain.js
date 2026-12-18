// Settling Grain: two friends, one window, rain — in one bit.
//
// Big, blocky, low fidelity: a 128x72 grid, flat black, flat
// white, and dither only where the gray has to live — the
// ball on Norm's antenna. Moose's blush is a plain black
// dash on each cheek: at this size a dash reads, a dither
// doesn't.
// Everything else is a bold flat shape with a hard edge, the
// way the first Macintosh drew. The scene never moves. The
// grain breathes, a little, and that is all.
//
// Moose on the left: a cream plush body, one pale oval face,
// two black bead eyes, a small smile, blush worn as a tight
// checker on each cheek. Norm on the right: a smooth white
// dome, two huge black eyes with one white sparkle each, a
// wavy mouth, one flipper out, and his antenna — a stepped
// line rising to a small ball. Both are pixel maps below,
// drawn by hand, cell by cell.
//
// The method is Norm's lid (https://github.com/77smith-norm/lid,
// MIT): grayscale luminance in [0, 1]; Bayer ordered dithering
// with the threshold matrix built recursively, as lid builds
// it; and lid's shuffled-Bayer traversal — Bayer values taken
// as a visiting order, shuffled within each offset by a seeded
// PRNG (mulberry32) — as the order in which cells settle.
// Flat tones sit at 0 or 1, where no threshold can touch them,
// so the bold shapes hold perfectly still; only the mid-tones
// shimmer. Like the Autolith mascot, the picture starts
// almost invisible and builds over about twelve seconds.
// Reduced motion gets one settled frame, held.
//
// Sound, on the button only (nothing autoplays): rain made
// from filtered noise, a low electric drone from two detuned
// oscillators, and now and then a short, quiet, digital blip.
// No audio files; WebAudio makes it live, and the button
// stops it clean.
//
// This file also runs under Node, for the page's stills: with
// no document present it only exports its renderer.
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

  // --- the grid: few cells, each one a big block ---
  const W = 128;
  const H = 72;
  const BUILD_SECONDS = 12;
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
  // Returns rank[i] in [0, 1): when a cell settles.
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

  // --- the figures: pixel maps, drawn by hand ---
  // K black · W white · B blush (a dither) ·
  // G gold (a half dither) · . clear
  const INK = { K: 0.0, W: 1.0, B: 0.32, G: 0.5 };

  // Moose: the smaller bench size. Bead eyes, smile, blush.
  const MOOSE = [
    "......KKKKKKKKKKKK......",
    "....KKWWWWWWWWWWWWKK....",
    "..KKWWWWWWWWWWWWWWWWKK..",
    ".KWWWWWWWWWWWWWWWWWWWWK.",
    ".KWWWWWWWWWWWWWWWWWWWWK.",
    ".KWWWWWWWWWWWWWWWWWWWWK.",
    ".KWWWWWKKKWWWWKKKWWWWWK.",
    ".KWWWWWKKKWWWWKKKWWWWWK.",
    ".KWWWWWKKKWWWWKKKWWWWWK.",
    ".KWWWWWWWWWWWWWWWWWWWWK.",
    ".KWWWWWWWWWWWWWWWWWWWWK.",
    ".KWKKKWWWWKWWKWWWWKKKWK.",
    ".KWWWWWWWWWKKWWWWWWWWWK.",
    ".KWWWWWWWWWWWWWWWWWWWWK.",
    ".KWWWWWWWWWWWWWWWWWWWWK.",
    ".KWWWWWWWWWWWWWWWWWWWWK.",
    ".KWWWWWWWWWWWWWWWWWWWWK.",
    "KKWWWWWWWWWWWWWWWWWWWWKK",
    "KKWWWWWWWWWWWWWWWWWWWWKK",
    ".KWWWWWWWWWWWWWWWWWWWWK.",
    ".KWWWWWWWWWWWWWWWWWWWWK.",
    ".KWWWWWWWWWWWWWWWWWWWWK.",
    ".KWWWWWWWWWWWWWWWWWWWWK.",
    ".KWWWWWWWWWWWWWWWWWWWWK.",
    ".KWWWWWWWWWWWWWWWWWWWWK.",
    ".KWWWWWWWWWWWWWWWWWWWWK.",
    ".KWWWWWWWWWWWWWWWWWWWWK.",
    ".KWWWWWWWWWWWWWWWWWWWWK.",
    ".KWWWWWWWWWWWWWWWWWWWWK.",
    "..KKKKKKKKKKKKKKKKKKKK..",
  ];

  // Norm: rounder, a little shorter. Huge sparkle eyes, a wave
  // for a mouth, one flipper out, the antenna and its ball.
  const NORM = [
    "...................KK...",
    "..................KGGK..",
    "...................KK...",
    "..................K.....",
    ".................K......",
    "................K.......",
    "...............K........",
    ".....KKKKKKKKKKKKKK.....",
    "...KKWWWWWWWWWWWWWWKK...",
    "..KWWWWWWWWWWWWWWWWWWK..",
    ".KWWWWWWWWWWWWWWWWWWWWK.",
    ".KWWWWWWWWWWWWWWWWWWWWK.",
    ".KWWWWWWWWWWWWWWWWWWWWK.",
    ".KWWWWWKKWWWWWWKKWWWWWK.",
    ".KWWWWKKKKWWWWKKKKWWWWK.",
    ".KWWWWKWKKWWWWKWKKWWWWK.",
    ".KWWWWKKKKWWWWKKKKWWWWK.",
    ".KWWWWKKKKWWWWKKKKWWWWKK",
    ".KWWWWWKKWWWWWWKKWWWWWKK",
    ".KWWWWWWWWWWWWWWWWWWWWK.",
    "KKWWWWWWWWKWWKWWWWWWWWK.",
    "KKWWWWWWWKWKKWKWWWWWWWK.",
    ".KWWWWWWWWWWWWWWWWWWWWK.",
    ".KWWWWWWWWWWWWWWWWWWWWK.",
    ".KWWWWWWWWWWWWWWWWWWWWK.",
    ".KWWWWWWWWWWWWWWWWWWWWK.",
    ".KWWWWWWWWWWWWWWWWWWWWK.",
    ".KWWWWWWWWWWWWWWWWWWWWK.",
    "..KWWWWWWWWWWWWWWWWWWK..",
    "....KKKKKKKKKKKKKKKK....",
  ];

  // --- the scene, drawn in luminance ---
  function buildLuminance() {
    const lum = new Float32Array(W * H); // the room: flat black
    const set = (x, y, v) => {
      x = Math.round(x); y = Math.round(y);
      if (x >= 0 && x < W && y >= 0 && y < H) lum[y * W + x] = v;
    };
    const rect = (x0, y0, x1, y1, v) => {
      for (let y = y0; y < y1; y++) for (let x = x0; x < x1; x++) set(x, y, v);
    };
    const blit = (map, ox, oy) => {
      for (let r = 0; r < map.length; r++) {
        const row = map[r];
        for (let c = 0; c < row.length; c++) {
          const v = INK[row[c]];
          if (v !== undefined) set(ox + c, oy + r, v);
        }
      }
    };

    // one big window of light, flat white, with a black cross.
    // The window is much larger than the two of them: it runs
    // x 22..106, y 5..52, and they sit in front of its
    // lower panes.
    rect(22, 5, 106, 52, 1.0);
    rect(63, 5, 65, 52, 0.0);   // the upright
    rect(22, 27, 106, 28, 0.0); // the crossbar

    // the night, inside the glass: a blocky moon, ringed in
    // black, in the top-right pane; one black plus-star in
    // the top-left pane. Nothing floats in the black room.
    for (let dy = -3; dy <= 3; dy++) {
      for (let dx = -3; dx <= 3; dx++) {
        const d = Math.sqrt(dx * dx + dy * dy);
        if (d > 2.4 && d <= 3.6) set(92 + dx, 14 + dy, 0.0);
      }
    }
    set(34, 12, 0.0);
    set(33, 12, 0.0); set(35, 12, 0.0); set(34, 11, 0.0); set(34, 13, 0.0);

    // the two of them, on the bench, in the light — heads
    // well below the window's top, bottoms at the seat line
    blit(MOOSE, 40, 22);
    blit(NORM, 66, 22);

    // the bench: one white slab on the sill line, wider
    // than the pair and a little wider than the window —
    // the seat they sit on and the sill in one. White, so
    // it reads against the black room; their black bottom
    // edges rest on it.
    rect(20, 52, 108, 55, 1.0);

    // short legs hanging in front of the bench, flat feet
    const leg = (x) => {
      for (let y = 56; y < 64; y++) {
        set(x, y, 0.0); set(x + 1, y, 1.0); set(x + 2, y, 0.0);
      }
      set(x - 1, 64, 0.0);
      rect(x, 64, x + 3, 65, 1.0);
      set(x + 3, 64, 0.0);
    };
    leg(47); leg(56);   // Moose
    leg(73); leg(82);   // Norm

    // bench posts, white against the black, at the bar's ends
    rect(30, 56, 32, 65, 1.0);
    rect(96, 56, 98, 65, 1.0);

    // the floor: one thin white line, so the feet rest on
    // something and the room has a ground
    rect(10, 65, 118, 66, 1.0);

    return lum;
  }

  const LUM = buildLuminance();
  const BAYER = generateBayerMatrix(1); // 4x4
  const ORDER = shuffledBayerOrder(W, H, 4, SEED);

  // Render one frame. progress in [0,1] is the build-in; time
  // is seconds since settling, for the shimmer. Returns a
  // Uint8Array of 0 (black) / 1 (white) per cell.
  function renderFrame(progress, time) {
    const out = new Uint8Array(W * H);
    const p = Math.max(0, Math.min(1, progress));
    const settled = 1 - Math.pow(1 - p, 1.6);
    const shimmerAmp = p >= 1 ? 0.06 : 0.015;
    for (let y = 0; y < H; y++) {
      for (let x = 0; x < W; x++) {
        const i = y * W + x;
        if (ORDER[i] > settled) { out[i] = 1; continue; } // not settled yet: paper
        const b = BAYER.data[(y % BAYER.size) * BAYER.size + (x % BAYER.size)];
        // only the mid-tones may breathe; flat black and flat
        // white are beyond the threshold's reach and hold still
        const lum = LUM[i];
        const wobble = (lum > 0.05 && lum < 0.95)
          ? shimmerAmp * Math.sin(time * 0.55 + b * Math.PI * 2)
          : 0;
        out[i] = lum > b + wobble ? 1 : 0;
      }
    }
    return out;
  }

  function renderSettled(time) {
    return renderFrame(1, time || 0);
  }

  // --- sound: rain, a tone, and now and then a blip ---
  // Made live with WebAudio; nothing plays until the button.
  function makeSound(button) {
    let ctx = null;
    let master = null;
    let blipTimer = null;
    let on = false;

    function start() {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return;
      ctx = new AC();
      master = ctx.createGain();
      master.gain.value = 0.0;
      master.connect(ctx.destination);
      master.gain.setTargetAtTime(0.15, ctx.currentTime, 0.4);

      // rain: white noise through a lowpass, its level wandering
      const len = 2 * ctx.sampleRate;
      const buffer = ctx.createBuffer(1, len, ctx.sampleRate);
      const data = buffer.getChannelData(0);
      for (let i = 0; i < len; i++) data[i] = Math.random() * 2 - 1;
      const noise = ctx.createBufferSource();
      noise.buffer = buffer;
      noise.loop = true;
      const lowpass = ctx.createBiquadFilter();
      lowpass.type = "lowpass";
      lowpass.frequency.value = 900;
      const rainGain = ctx.createGain();
      rainGain.gain.value = 0.42;
      const wander = ctx.createOscillator();
      wander.frequency.value = 0.07;
      const wanderDepth = ctx.createGain();
      wanderDepth.gain.value = 0.14;
      wander.connect(wanderDepth);
      wanderDepth.connect(rainGain.gain);
      noise.connect(lowpass);
      lowpass.connect(rainGain);
      rainGain.connect(master);
      noise.start();
      wander.start();

      // the tone: two detuned oscillators, beating slowly
      const toneGain = ctx.createGain();
      toneGain.gain.value = 0.16;
      toneGain.connect(master);
      for (const [freq, type, g] of [[55, "sine", 0.6], [55.4, "sine", 0.4], [82.41, "triangle", 0.3]]) {
        const osc = ctx.createOscillator();
        osc.type = type;
        osc.frequency.value = freq;
        const og = ctx.createGain();
        og.gain.value = g;
        osc.connect(og);
        og.connect(toneGain);
        osc.start();
      }

      // digital: a rare, soft, short square blip — data, not melody
      const blipFreqs = [440, 523.25, 659.25, 880, 1046.5];
      const blip = () => {
        if (!on || !ctx) return;
        const osc = ctx.createOscillator();
        osc.type = "square";
        osc.frequency.value = blipFreqs[Math.floor(Math.random() * blipFreqs.length)];
        const g = ctx.createGain();
        const t = ctx.currentTime;
        g.gain.setValueAtTime(0.0, t);
        g.gain.linearRampToValueAtTime(0.045, t + 0.012);
        g.gain.exponentialRampToValueAtTime(0.0001, t + 0.09);
        osc.connect(g);
        g.connect(master);
        osc.start(t);
        osc.stop(t + 0.1);
        blipTimer = setTimeout(blip, 4000 + Math.random() * 11000);
      };
      blipTimer = setTimeout(blip, 2500 + Math.random() * 5000);
      on = true;
    }

    function stop() {
      on = false;
      if (blipTimer) { clearTimeout(blipTimer); blipTimer = null; }
      if (ctx && master) {
        master.gain.setTargetAtTime(0.0, ctx.currentTime, 0.15);
        const closing = ctx;
        setTimeout(() => closing.close(), 350);
      }
      ctx = null;
      master = null;
    }

    button.addEventListener("click", () => {
      if (on) {
        stop();
        button.textContent = "Sound";
        button.setAttribute("aria-pressed", "false");
      } else {
        start();
        if (ctx) {
          button.textContent = "Silence";
          button.setAttribute("aria-pressed", "true");
        }
      }
    });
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

    const soundButton = document.querySelector("[data-grain-sound]");
    if (soundButton) makeSound(soundButton);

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
