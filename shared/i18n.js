/* Spanish / English switch shared by every dashboard.
 *
 * The language comes from, in order: ?lang=es|en in the URL, the visitor's last
 * choice, and the browser language. Each page registers its own strings with
 * I18N.add() and re-renders when I18N.onChange() fires.
 */
const I18N = (() => {
  const LANGS = ["es", "en"];
  const KEY = "plantaDemo.lang";
  const dict = { es: {}, en: {} };
  const listeners = [];

  function initial() {
    const asked = new URLSearchParams(location.search).get("lang");
    if (LANGS.includes(asked)) return asked;
    try {
      const saved = localStorage.getItem(KEY);
      if (LANGS.includes(saved)) return saved;
    } catch (e) { /* private mode: fall through */ }
    return (navigator.language || "").toLowerCase().startsWith("es") ? "es" : "en";
  }

  let lang = initial();
  document.documentElement.lang = lang;

  function add(strings) {
    for (const l of LANGS) Object.assign(dict[l], strings[l] || {});
  }

  /* t("key", {n: 3}) fills {n} placeholders. Falls back to Spanish, then to the key. */
  function t(key, vars) {
    let text = dict[lang][key] ?? dict.es[key] ?? key;
    if (vars) text = text.replace(/\{(\w+)\}/g, (_, k) => (vars[k] ?? ""));
    return text;
  }

  /* For data that carries both languages: {es: "...", en: "..."}. */
  function pick(value) {
    if (value == null || typeof value !== "object") return value ?? "";
    return value[lang] ?? value.es ?? "";
  }

  function locale() { return lang === "es" ? "es-PE" : "en-US"; }

  /* Static text marked with data-i18n="key". */
  function apply(root = document) {
    root.querySelectorAll("[data-i18n]").forEach(el => { el.textContent = t(el.dataset.i18n); });
    root.querySelectorAll("[data-i18n-title]").forEach(el => { el.title = t(el.dataset.i18nTitle); });
  }

  function set(next) {
    if (!LANGS.includes(next) || next === lang) return;
    lang = next;
    document.documentElement.lang = lang;
    try { localStorage.setItem(KEY, lang); } catch (e) { /* ignore */ }
    const url = new URL(location.href);
    if (url.searchParams.has("lang")) {
      url.searchParams.set("lang", lang);
      history.replaceState(null, "", url);
    }
    apply();
    renderSwitches();
    listeners.forEach(fn => fn(lang));
  }

  /* <span data-lang-switch></span> becomes a two-button ES | EN toggle. */
  function renderSwitches() {
    document.querySelectorAll("[data-lang-switch]").forEach(box => {
      box.classList.add("lang-switch");
      box.setAttribute("role", "group");
      box.setAttribute("aria-label", lang === "es" ? "Idioma" : "Language");
      box.innerHTML = LANGS.map(l =>
        `<button type="button" data-lang="${l}" aria-pressed="${l === lang}">${l.toUpperCase()}</button>`
      ).join("");
      box.querySelectorAll("button").forEach(b => b.addEventListener("click", () => set(b.dataset.lang)));
    });
  }

  function onChange(fn) { listeners.push(fn); }

  document.addEventListener("DOMContentLoaded", () => { apply(); renderSwitches(); });

  return { add, t, pick, locale, apply, set, onChange, get lang() { return lang; } };
})();
