(() => {
  let lang = new URLSearchParams(location.search).get("lang") || localStorage.getItem("larntorha-language") || "th";
  const set = (next) => {
    lang = next === "en" ? "en" : "th";
    document.documentElement.lang = lang;
    document.querySelectorAll("[data-th][data-en]").forEach((el) => { el.textContent = el.dataset[lang]; });
    document.querySelectorAll(".lang").forEach((b) => { const on = b.dataset.lang === lang; b.classList.toggle("active", on); b.setAttribute("aria-pressed", String(on)); });
    localStorage.setItem("larntorha-language", lang);
  };
  document.querySelectorAll(".lang").forEach((b) => b.addEventListener("click", () => set(b.dataset.lang)));
  set(lang);
})();
