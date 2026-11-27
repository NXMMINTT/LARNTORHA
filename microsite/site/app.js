(() => {
  "use strict";

  const slides = Array.from({ length: 10 }, (_, i) => ({
    key: String(i + 1),
    thTitle: `สไลด์ ${i + 1}`,
    enTitle: `Slide ${i + 1}`,
    thSummary: "",
    enSummary: "",
    thAlt: `สไลด์นำเสนอหลานโทรหา หน้า ${i + 1}`,
    enAlt: `LarnTorHa presentation slide ${i + 1}`,
  }));

  const $ = (selector) => document.querySelector(selector);
  const image = $("#slide-image");
  const source = $("#slide-source");
  const title = $("#slide-title");
  const summary = $("#slide-summary");
  const count = $("#slide-count");
  const frame = $(".slide-frame");
  const prev = $("#prev");
  const next = $("#next");
  const dots = $("#slide-dots");
  let current = 0;
  let language = new URLSearchParams(location.search).get("lang") || localStorage.getItem("larntorha-language") || "th";
  if (language !== "en") language = "th";

  function text(key) {
    return language === "th" ? key.th : key.en;
  }

  function setLanguage(lang) {
    language = lang === "en" ? "en" : "th";
    document.documentElement.lang = language;
    document.title = language === "th" ? "หลานโทรหา · LarnTorHa" : "LarnTorHa · A caring check-in every day";
    document.querySelectorAll("[data-th][data-en]").forEach((el) => {
      el.textContent = el.dataset[language];
    });
    document.querySelectorAll("[data-label-th][data-label-en]").forEach((el) => {
      el.setAttribute("aria-label", el.dataset[`label${language === "th" ? "Th" : "En"}`]);
    });
    document.querySelectorAll(".lang").forEach((button) => {
      const active = button.dataset.lang === language;
      button.classList.toggle("active", active);
      button.setAttribute("aria-pressed", String(active));
    });
    localStorage.setItem("larntorha-language", language);
    const url = new URL(location.href);
    if (language === "en") url.searchParams.set("lang", "en");
    else url.searchParams.delete("lang");
    history.replaceState(null, "", url);
    render(false);
  }

  function render(animate = true) {
    const slide = slides[current];
    const n = current + 1;
    image.src = `img/slides/${n}.webp`;
    source.srcset = `img/slides/${n}-sm.webp`;
    image.alt = language === "th" ? slide.thAlt : slide.enAlt;
    title.textContent = language === "th" ? slide.thTitle : slide.enTitle;
    if (summary) summary.textContent = language === "th" ? slide.thSummary : slide.enSummary;
    count.textContent = `${n} / ${slides.length}`;
    prev.disabled = current === 0;
    next.querySelector("span:not([aria-hidden])").textContent =
      current === slides.length - 1
        ? language === "th" ? "เปิดเดโม" : "Live demo"
        : language === "th" ? "ถัดไป" : "Next";
    next.querySelector("span[aria-hidden]").textContent = current === slides.length - 1 ? "↓" : "→";
    dots.querySelectorAll("button").forEach((dot, i) => {
      const active = i === current;
      dot.classList.toggle("active", active);
      dot.setAttribute("aria-current", active ? "step" : "false");
      dot.setAttribute("aria-label", language === "th" ? `ไปสไลด์ ${i + 1}` : `Go to slide ${i + 1}`);
    });
    if (animate) {
      frame.classList.remove("changing");
      requestAnimationFrame(() => frame.classList.add("changing"));
    }
  }

  function go(to) {
    current = Math.max(0, Math.min(slides.length - 1, to));
    render();
  }

  slides.forEach((_, i) => {
    const dot = document.createElement("button");
    dot.type = "button";
    dot.className = "slide-dot";
    dot.addEventListener("click", () => go(i));
    dots.append(dot);
  });

  prev.addEventListener("click", () => go(current - 1));
  next.addEventListener("click", () => {
    if (current === slides.length - 1) $("#demo").scrollIntoView({ behavior: "smooth" });
    else go(current + 1);
  });
  document.querySelectorAll(".lang").forEach((button) => button.addEventListener("click", () => setLanguage(button.dataset.lang)));
  document.addEventListener("keydown", (event) => {
    if (event.altKey || event.ctrlKey || event.metaKey || event.target.matches("input, textarea, select")) return;
    if (event.key === "ArrowLeft") go(current - 1);
    if (event.key === "ArrowRight") {
      if (current === slides.length - 1) $("#demo").scrollIntoView({ behavior: "smooth" });
      else go(current + 1);
    }
  });

  const zoom = document.createElement("dialog");
  zoom.className = "zoom";
  zoom.innerHTML = '<button type="button" class="zoom-close" aria-label="Close">×</button><img alt="" />';
  document.body.append(zoom);
  frame.style.cursor = "zoom-in";
  frame.addEventListener("click", () => {
    zoom.querySelector("img").src = image.src;
    zoom.querySelector("img").alt = image.alt;
    zoom.showModal();
  });
  zoom.addEventListener("click", () => zoom.close());

  setLanguage(language);
})();
