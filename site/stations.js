// Between Stations: a canvas with a dial it keeps turning.
//
// A hidden dial wanders a band of five stations. Near a station,
// everything agrees for a while — the lattice holds its angle,
// the ribbons run in neighbouring hues, the words nearly read.
// Between stations, nothing agrees: the lattice slips, the hues
// scatter, the words come apart into letters, and now and then
// the whole picture shears sideways for a few frames. The pieces
// never stop being one picture. It never repeats and it never
// finishes; the trail canvas underneath keeps faint ghosts of
// everywhere it has already been.
//
// Seeded from the clock on every visit, so no two viewings run
// the same. ?seed=N pins a run, and ?still=SECONDS fast-forwards
// one and paints a single frame — that is how the page's stills
// were caught, and how reduced motion sees it: one held frame.
(() => {
  const live = document.querySelector("[data-stations-canvas]");
  const trailC = document.querySelector("[data-stations-trail]");
  if (!live || !trailC) return;
  const ctx = live.getContext("2d");
  const tctx = trailC.getContext("2d");
  if (!ctx || !tctx) return;

  const params = new URLSearchParams(location.search);
  const seedParam = Number.parseInt(params.get("seed") || "", 10);
  const stillParam = Number.parseFloat(params.get("still") || "");
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;

  // mulberry32: a small seeded rng, so a pinned seed replays.
  function mulberry32(a) {
    return function () {
      a |= 0; a = (a + 0x6D2B79F5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  const seed = Number.isFinite(seedParam)
    ? seedParam
    : reduced ? 1207 : (Date.now() % 2147483646) + 1;
  const rand = mulberry32(seed);
  const rr = (a, b) => a + rand() * (b - a);
  const pick = (arr) => arr[Math.floor(rand() * arr.length) % arr.length];
  const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
  const lerp = (a, b, t) => a + (b - a) * t;

  // --- the band: five stations, each with its own hue and angle ---
  const STATIONS = [0.08, 0.29, 0.50, 0.71, 0.90].map((pos, i) => ({
    pos,
    hueOff: [0, 128, 205, 318, 44][i],
    angle: [-0.42, 0.18, -0.06, 0.5, -0.24][i],
  }));
  const dial = { pos: rr(0, 1), vel: rr(-0.004, 0.004) };
  let hueBase = rr(0, 360);
  let coh = 0;               // coherence, eased: 1 at a station, 0 between
  let cohTarget = 0;
  let nearStation = STATIONS[0];
  let latticeAngle = 0;
  let swell = 0;             // a slow breathing in the light
  let time = 0;
  let wasLocked = false;

  function dialDist(a, b) {
    const d = Math.abs(a - b) % 1;
    return Math.min(d, 1 - d);
  }

  // --- the ground ---
  const GROUND = "hsl(263, 45%, 9%)";
  function paintGround(c, w, h) {
    c.fillStyle = GROUND;
    c.fillRect(0, 0, w, h);
  }

  // --- ribbons: pens that draw on the trail canvas and stay ---
  const pens = [];
  function newPen(w, h) {
    return {
      x: rr(0, w), y: rr(0, h),
      head: rr(0, Math.PI * 2),
      speed: rr(1.3, 2.6),
      hueOff: rr(-30, 30),
      width: rr(1.1, 3.2),
      phase: rr(0, 100),
    };
  }

  // --- glyphs: words that hold together only near a station ---
  const WORDS = [
    "velora", "signal", "the undertow", "ostinato", "paper weather",
    "low choir", "meridian", "unwritten", "soft static", "marrow",
    "lumen", "north dial", "a held note", "the long room", "vesper",
    "tuning", "alloy", "the far field", "pale machinery", "orison",
  ];
  const glyphs = [];
  function newGlyph(w, h, anywhere) {
    const word = pick(WORDS);
    const g = {
      word,
      x: rr(0, w), y: anywhere ? rr(0, h) : rr(-30, h + 30),
      vx: rr(-3, 3), vy: rr(-2, 2),
      size: rand() < 0.12 ? rr(34, 48) : rr(13, 28),
      italic: rand() < 0.5,
      hueOff: rr(-40, 40),
      threshold: rr(0.05, 0.75),
      rot: rr(-0.4, 0.4),
      mirror: rand() < 0.3,
      life: 0, ttl: rr(7, 16),
      bucket: -1, shown: "",
      sliceAt: Math.floor(rr(0, Math.max(1, word.length - 2))),
    };
    return g;
  }
  function glyphText(g) {
    // bucket: 0 broken, 1 fraying, 2 whole — per-glyph thresholds,
    // so the field shimmers at the edge of reading instead of
    // snapping all at once.
    const pc = clamp((coh - g.threshold) * 3.2, 0, 1);
    const bucket = pc <= 0.05 ? 0 : pc >= 0.95 ? 2 : 1;
    if (bucket === g.bucket) return g.shown;
    g.bucket = bucket;
    if (bucket === 2) g.shown = g.word;
    else if (bucket === 0) {
      g.shown = g.word.slice(g.sliceAt, g.sliceAt + (rand() < 0.4 ? 1 : 2)) || "·";
    } else {
      g.shown = [...g.word].map((ch, i) =>
        (ch !== " " && (i * 7 + g.sliceAt) % 3 === 0) ? "·" : ch).join("");
    }
    return g.shown;
  }

  // --- shards: loose geometry that answers to no one ---
  const KINDS = ["tri", "ring", "arc", "cross"];
  const shards = [];
  function newShard(w, h) {
    return {
      kind: pick(KINDS),
      x: rr(0, w), y: rr(0, h),
      vx: rr(-9, 9), vy: rr(-7, 7),
      rot: rr(0, Math.PI * 2), vr: rr(-0.5, 0.5),
      size: rr(6, 26), hueOff: rr(-90, 90),
      life: 0, ttl: rr(6, 15),
    };
  }

  // --- bursts: energy arriving from outside the system ---
  const bursts = [];
  function burst(x, y, hue) {
    bursts.push({ x, y, r: 2, life: 1, hue, dots: 14 });
    if (bursts.length > 6) bursts.shift();
  }

  // --- the room: a pointer stirs what it passes ---
  const room = { x: -9999, y: -9999, energy: 0 };
  live.parentElement.addEventListener("pointermove", (e) => {
    const r = live.getBoundingClientRect();
    const nx = e.clientX - r.left, ny = e.clientY - r.top;
    const d = Math.hypot(nx - room.x, ny - room.y);
    room.energy = clamp(room.energy + d * 0.004, 0, 1);
    room.x = nx; room.y = ny;
  }, { passive: true });
  live.parentElement.addEventListener("pointerdown", (e) => {
    const r = live.getBoundingClientRect();
    dial.vel += (rand() < 0.5 ? -1 : 1) * rr(0.004, 0.010);
    burst(e.clientX - r.left, e.clientY - r.top,
          hueBase + nearStation.hueOff);
  });

  let W = 0, H = 0;
  function resize() {
    const dpr = Math.min(devicePixelRatio || 1, 1.5);
    const w = Math.round(live.clientWidth * dpr);
    const h = Math.round(live.clientHeight * dpr);
    if (!w || !h || (w === W && h === H)) return;
    W = w; H = h;
    for (const c of [live, trailC]) { c.width = w; c.height = h; }
    paintGround(tctx, W, H);
    paintGround(ctx, W, H);
    if (!pens.length) for (let i = 0; i < 6; i++) pens.push(newPen(W, H));
    if (!glyphs.length) for (let i = 0; i < 42; i++) glyphs.push(newGlyph(W, H, true));
    if (!shards.length) for (let i = 0; i < 22; i++) shards.push(newShard(W, H));
  }

  function hueAt(off, scatter) {
    const base = hueBase + nearStation.hueOff * coh;
    return (base + off * (1 + scatter * (1 - coh) * 3) + 360) % 360;
  }

  function step(dt) {
    time += dt;
    hueBase = (hueBase + dt * 1.1) % 360;
    swell = Math.sin(time * 0.11) * 0.5 + Math.sin(time * 0.043 + 2) * 0.5;

    // the dial wanders; sometimes it hunts around a station
    dial.vel += (rand() - 0.5) * 0.00016;
    dial.vel *= 0.998;
    dial.pos = (dial.pos + dial.vel * dt * 60 + 1) % 1;
    let best = 1;
    for (const s of STATIONS) {
      const d = dialDist(dial.pos, s.pos);
      if (d < best) { best = d; nearStation = s; }
    }
    cohTarget = clamp(1 - best / 0.15, 0, 1);
    cohTarget = cohTarget * cohTarget * (3 - 2 * cohTarget);
    coh += (cohTarget - coh) * Math.min(1, dt * 0.55);
    latticeAngle += ((nearStation.angle * coh + time * 0.008 * (1 - coh))
                     - latticeAngle) * Math.min(1, dt * 0.8);
    room.energy *= Math.pow(0.4, dt);

    const locked = coh > 0.82;
    if (locked && !wasLocked) {
      burst(rr(W * 0.2, W * 0.8), rr(H * 0.2, H * 0.8),
            hueBase + nearStation.hueOff);
    }
    wasLocked = locked;
    if (coh < 0.25 && rand() < dt * 0.05) burst(rr(0, W), rr(0, H), hueBase + rr(-90, 90));

    // --- trail canvas: the veil, then the ribbons ---
    // The veil is thin on purpose: a ribbon should haunt the
    // picture for half a minute, not vanish in a second. Static
    // smears its ghosts away a little faster than a lock does.
    tctx.fillStyle = `hsla(263, 45%, 9%, ${0.006 + (1 - coh) * 0.014})`;
    tctx.fillRect(0, 0, W, H);
    for (const p of pens) {
      const field = Math.sin(p.x * 0.004 + time * 0.3 + p.phase)
                  + Math.cos(p.y * 0.005 - time * 0.21 + p.phase);
      let want = field * 0.6;
      if (coh > 0.4) {
        // near a station the pens fall in with the lattice angle
        const la = latticeAngle + Math.round((p.head - latticeAngle) / (Math.PI / 2)) * (Math.PI / 2);
        want = lerp(want, la, (coh - 0.4) * 1.2);
      }
      let dh = want - p.head;
      while (dh > Math.PI) dh -= Math.PI * 2;
      while (dh < -Math.PI) dh += Math.PI * 2;
      p.head += dh * 0.045 + (rand() - 0.5) * 0.14 * (1 - coh);
      const nx = p.x + Math.cos(p.head) * p.speed * (1 + room.energy * 0.6);
      const ny = p.y + Math.sin(p.head) * p.speed * (1 + room.energy * 0.6);
      const sat = 55 + coh * 25 + rand() * 18 * (1 - coh);
      const lig = 58 + swell * 6 + coh * 8;
      const hue = hueAt(p.hueOff, 1);
      tctx.lineCap = "round";
      // a wide, faint under-stroke first — the ribbon's glow —
      // then its bright core
      tctx.strokeStyle = `hsla(${hue}, ${sat}%, ${lig}%, 0.10)`;
      tctx.lineWidth = p.width * 3.4;
      tctx.beginPath();
      tctx.moveTo(p.x, p.y);
      tctx.lineTo(nx, ny);
      tctx.stroke();
      tctx.strokeStyle = `hsla(${hue}, ${sat}%, ${lig + 6}%, 0.62)`;
      tctx.lineWidth = p.width;
      tctx.beginPath();
      tctx.moveTo(p.x, p.y);
      tctx.lineTo(nx, ny);
      tctx.stroke();
      p.x = nx; p.y = ny;
      // a pen that leaves, or breaks, starts again elsewhere —
      // the line is allowed to be disjointed
      if (p.x < -20 || p.x > W + 20 || p.y < -20 || p.y > H + 20
          || rand() < 0.0012 * (1 - coh) + 0.0002) {
        Object.assign(p, newPen(W, H));
      }
    }

    // --- live canvas ---
    ctx.clearRect(0, 0, W, H);

    // the lattice: points on a turning grid, joined when it holds
    const gap = 92;
    const ca = Math.cos(latticeAngle), sa = Math.sin(latticeAngle);
    const cx = W / 2, cy = H / 2;
    const R = Math.hypot(W, H) / 2 + gap;
    const jit = (1 - coh) * 7;
    ctx.fillStyle = `hsla(${hueAt(0, 0.4)}, 40%, 72%, ${0.16 + coh * 0.22})`;
    const pts = [];
    for (let gx = -R; gx <= R; gx += gap) {
      const row = [];
      for (let gy = -R; gy <= R; gy += gap) {
        const jx = (rand() - 0.5) * 2 * jit, jy = (rand() - 0.5) * 2 * jit;
        row.push([cx + gx * ca - gy * sa + jx, cy + gx * sa + gy * ca + jy]);
      }
      pts.push(row);
    }
    for (const row of pts) for (const [x, y] of row) {
      if (x < -10 || x > W + 10 || y < -10 || y > H + 10) continue;
      ctx.beginPath(); ctx.arc(x, y, 1.6, 0, Math.PI * 2); ctx.fill();
    }
    if (coh > 0.5) {
      ctx.strokeStyle = `hsla(${hueAt(0, 0.4)}, 45%, 70%, ${(coh - 0.5) * 0.55})`;
      ctx.lineWidth = 1;
      ctx.beginPath();
      for (let i = 0; i < pts.length; i++) for (let j = 0; j < pts[i].length; j++) {
        const [x, y] = pts[i][j];
        if (x < -gap || x > W + gap || y < -gap || y > H + gap) continue;
        if (pts[i][j + 1]) { ctx.moveTo(x, y); ctx.lineTo(pts[i][j + 1][0], pts[i][j + 1][1]); }
        if (pts[i + 1] && pts[i + 1][j]) { ctx.moveTo(x, y); ctx.lineTo(pts[i + 1][j][0], pts[i + 1][j][1]); }
      }
      ctx.stroke();
    }

    // shards
    for (let i = 0; i < shards.length; i++) {
      const s = shards[i];
      s.life += dt;
      if (s.life > s.ttl) { shards[i] = newShard(W, H); continue; }
      const stir = 1 + room.energy * 1.5;
      s.x += s.vx * dt * stir * (0.5 + (1 - coh));
      s.y += s.vy * dt * stir * (0.5 + (1 - coh));
      s.rot += s.vr * dt * (1 + (1 - coh) * 1.6);
      if (coh > 0.6) {
        const snap = Math.round(s.rot / (Math.PI / 2)) * (Math.PI / 2) + latticeAngle;
        s.rot += (snap - s.rot) * dt * 1.4;
      }
      const fade = Math.sin(Math.PI * clamp(s.life / s.ttl, 0, 1));
      ctx.save();
      ctx.translate(s.x, s.y);
      ctx.rotate(s.rot);
      ctx.strokeStyle = `hsla(${hueAt(s.hueOff, 1)}, ${55 + (1 - coh) * 20}%, ${66 + swell * 5}%, ${0.55 * fade})`;
      ctx.lineWidth = 1.3;
      ctx.beginPath();
      const r = s.size;
      if (s.kind === "tri") { ctx.moveTo(0, -r); ctx.lineTo(r * 0.87, r * 0.5); ctx.lineTo(-r * 0.87, r * 0.5); ctx.closePath(); }
      else if (s.kind === "ring") { ctx.arc(0, 0, r * 0.7, 0, Math.PI * 2); }
      else if (s.kind === "arc") { ctx.arc(0, 0, r, 0.4, Math.PI * 1.5); }
      else { ctx.moveTo(-r, 0); ctx.lineTo(r, 0); ctx.moveTo(0, -r); ctx.lineTo(0, r); }
      ctx.stroke();
      ctx.restore();
      if (s.x < -40) s.x = W + 40; if (s.x > W + 40) s.x = -40;
      if (s.y < -40) s.y = H + 40; if (s.y > H + 40) s.y = -40;
    }

    // glyphs
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    for (let i = 0; i < glyphs.length; i++) {
      const g = glyphs[i];
      g.life += dt;
      if (g.life > g.ttl) { glyphs[i] = newGlyph(W, H, false); continue; }
      g.x += g.vx * dt * (1 + (1 - coh) * 0.8);
      g.y += g.vy * dt * (1 + (1 - coh) * 0.8);
      const dx = g.x - room.x, dy = g.y - room.y;
      const d2 = dx * dx + dy * dy;
      if (d2 < 19600 && room.energy > 0.05) {
        const d = Math.sqrt(d2) || 1;
        g.x += (dx / d) * room.energy * 34 * dt;
        g.y += (dy / d) * room.energy * 34 * dt;
        g.rot += (rand() - 0.5) * room.energy * dt * 3;
      }
      if (coh > 0.5) g.rot += (latticeAngle - g.rot) * dt * 0.9;
      else g.rot += (rand() - 0.5) * dt * 0.14;
      const fade = Math.sin(Math.PI * clamp(g.life / g.ttl, 0, 1));
      ctx.save();
      ctx.translate(g.x, g.y);
      ctx.rotate(g.rot);
      if (g.mirror && coh < 0.45) ctx.scale(-1, 1);
      ctx.font = `${g.italic ? "italic " : ""}600 ${g.size}px Georgia, "Times New Roman", serif`;
      ctx.fillStyle = `hsla(${hueAt(g.hueOff, 1)}, ${50 + coh * 20}%, ${70 + swell * 6}%, ${0.8 * fade})`;
      ctx.fillText(glyphText(g), 0, 0);
      ctx.restore();
      if (g.x < -80) g.x = W + 80; if (g.x > W + 80) g.x = -80;
      if (g.y < -60) g.y = H + 60; if (g.y > H + 60) g.y = -60;
    }

    // bursts
    for (let i = bursts.length - 1; i >= 0; i--) {
      const b = bursts[i];
      b.r += dt * 190;
      b.life -= dt * 0.9;
      if (b.life <= 0) { bursts.splice(i, 1); continue; }
      ctx.strokeStyle = `hsla(${b.hue % 360}, 70%, 74%, ${b.life * 0.5})`;
      ctx.lineWidth = 1.4;
      ctx.beginPath(); ctx.arc(b.x, b.y, b.r, 0, Math.PI * 2); ctx.stroke();
      ctx.fillStyle = `hsla(${b.hue % 360}, 75%, 78%, ${b.life * 0.8})`;
      for (let k = 0; k < b.dots; k++) {
        const a = (k / b.dots) * Math.PI * 2 + b.r * 0.01;
        ctx.beginPath();
        ctx.arc(b.x + Math.cos(a) * b.r, b.y + Math.sin(a) * b.r, 1.8, 0, Math.PI * 2);
        ctx.fill();
      }
    }

    // the shear: in deep static the picture sometimes slips
    if (coh < 0.35 && rand() < dt * 0.55) {
      const y = rr(0, H * 0.9), hh = rr(8, 46), dx = rr(-26, 26);
      ctx.drawImage(live, 0, y, W, hh, dx, y, W, hh);
    }
  }

  resize();
  addEventListener("resize", resize);

  const stillSeconds = Number.isFinite(stillParam)
    ? stillParam
    : reduced ? 47 : NaN;
  if (Number.isFinite(stillSeconds)) {
    // one held frame: run the dial forward in silence, paint once
    const steps = Math.min(Math.round(stillSeconds * 60), 60 * 300);
    for (let i = 0; i < steps; i++) step(1 / 60);
    return;
  }

  let visible = true;
  if ("IntersectionObserver" in window) {
    new IntersectionObserver(([e]) => { visible = e.isIntersecting; }).observe(live);
  }
  let last = performance.now();
  let acc = 0;
  function frame(now) {
    requestAnimationFrame(frame);
    if (document.hidden || !visible) { last = now; return; }
    resize();
    acc += Math.min((now - last) / 1000, 0.1);
    last = now;
    let n = 0;
    while (acc >= 1 / 60 && n < 3) { step(1 / 60); acc -= 1 / 60; n++; }
    if (n === 3) acc = 0;
  }
  requestAnimationFrame(frame);
})();
