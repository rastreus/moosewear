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

  // ← → flip through days (or months).
  document.addEventListener("keydown", (e) => {
    if (e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
    if (e.target.closest("input, textarea, select, [contenteditable]")) return;
    const rel = { ArrowLeft: "prev", ArrowRight: "next" }[e.key];
    const link = rel && document.querySelector(`a[rel~="${rel}"]`);
    if (link) location.href = link.href;
  });
})();
