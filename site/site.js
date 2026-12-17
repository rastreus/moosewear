// moosewear: the few things a static page can't know at build time.
(() => {
  const pad = (n) => String(n).padStart(2, "0");
  const now = new Date();
  const today = `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;

  // The calendar was built on push day; the viewer's today moves on.
  for (const cell of document.querySelectorAll(".cal-day[data-date]")) {
    const day = cell.dataset.date;
    if (day === today) cell.classList.add("is-today");
    else if (day > today && !cell.classList.contains("has-fit")) cell.classList.add("is-future");
  }

  for (const label of document.querySelectorAll("[data-latest]")) {
    if (label.dataset.latest === today) label.textContent = "Today’s fit";
  }

  // The day's hero versions, one full-size slide at a time.
  // The latest version opens; ‹ › walk the sequence, so an
  // original like "Music in the Puddle" stays viewable large
  // beside its continuation. No-JS pages stack every slide.
  for (const show of document.querySelectorAll("[data-hero-show]")) {
    const slides = [...show.querySelectorAll(".hero-slide")];
    if (slides.length < 2) continue;
    const count = show.querySelector("[data-hero-count]");
    let at = Math.min(Number(show.dataset.heroStart) || 0,
                      slides.length - 1);
    const render = () => {
      slides.forEach((s, i) => { s.hidden = i !== at; });
      if (count) count.textContent = `${at + 1} of ${slides.length}`;
    };
    show.querySelector("[data-hero-prev]")
      ?.addEventListener("click", () => {
        at = (at - 1 + slides.length) % slides.length; render();
      });
    show.querySelector("[data-hero-next]")
      ?.addEventListener("click", () => {
        at = (at + 1) % slides.length; render();
      });
    render();
  }

  // A living painting: the day's hero, still until clicked, then
  // ten seconds of life that settle back onto the same frame.
  // The clip warms up on idle, once the page has loaded, so the
  // click is instant and nothing moves unasked. The play button
  // is only armed from here — no-JS keeps the still, as before.
  for (const wrap of document.querySelectorAll("[data-living]")) {
    const video = wrap.querySelector("[data-living-video]");
    const btn = wrap.querySelector("[data-living-play]");
    if (!video || !btn) continue;
    wrap.classList.add("is-armed");
    const warm = () => { video.preload = "auto"; video.load(); };
    if ("requestIdleCallback" in window) {
      requestIdleCallback(warm, { timeout: 4000 });
    } else {
      addEventListener("load", warm, { once: true });
    }
    const play = () => {
      if (!video.paused && !video.ended) return;
      if (video.ended) video.currentTime = 0;
      wrap.classList.add("is-playing");
      video.play()?.catch(() => wrap.classList.remove("is-playing"));
    };
    btn.addEventListener("click", play);
    wrap.addEventListener("click", (e) => {
      if (e.target.closest("a, button")) return;
      play();
    });
    video.addEventListener("ended", () => {
      wrap.classList.remove("is-playing");
    });
  }

  // The Everhalls special page: a reading-progress bar across the
  // top, and scenes that arrive as they scroll into view. Scenes
  // are only armed (hidden) from here, so no-JS keeps them visible.
  const ehBar = document.querySelector("[data-eh-progress]");
  if (ehBar) {
    const onScroll = () => {
      const max = document.documentElement.scrollHeight - innerHeight;
      ehBar.style.transform = `scaleX(${max > 0 ? scrollY / max : 0})`;
    };
    addEventListener("scroll", onScroll, { passive: true });
    onScroll();
    const scenes = document.querySelectorAll("[data-eh-scene]");
    if ("IntersectionObserver" in window) {
      const io = new IntersectionObserver((entries) => {
        for (const e of entries) {
          if (e.isIntersecting) {
            e.target.classList.add("is-inview");
            io.unobserve(e.target);
          }
        }
      }, { threshold: 0.25 });
      scenes.forEach((s) => { s.classList.add("eh-armed"); io.observe(s); });
    } else {
      scenes.forEach((s) => s.classList.add("is-inview"));
    }
  }

  // The Unmaking special page: same contract as Everhalls — a
  // reading-progress bar, scenes armed hidden only from here.
  const umBar = document.querySelector("[data-um-progress]");
  if (umBar) {
    const onScroll = () => {
      const max = document.documentElement.scrollHeight - innerHeight;
      umBar.style.transform = `scaleX(${max > 0 ? scrollY / max : 0})`;
    };
    addEventListener("scroll", onScroll, { passive: true });
    onScroll();
    const scenes = document.querySelectorAll("[data-um-scene]");
    if ("IntersectionObserver" in window) {
      const io = new IntersectionObserver((entries) => {
        for (const e of entries) {
          if (e.isIntersecting) {
            e.target.classList.add("is-inview");
            io.unobserve(e.target);
          }
        }
      }, { threshold: 0.25 });
      scenes.forEach((s) => { s.classList.add("um-armed"); io.observe(s); });
    } else {
      scenes.forEach((s) => s.classList.add("is-inview"));
    }
  }

  // ← → flip through days (or months).
  document.addEventListener("keydown", (e) => {
    if (e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
    if (e.target.closest("input, textarea, select, [contenteditable]")) return;
    const rel = { ArrowLeft: "prev", ArrowRight: "next" }[e.key];
    const link = rel && document.querySelector(`a[rel~="${rel}"]`);
    if (link) location.href = link.href;
  });
})();
