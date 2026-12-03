/* Theme and clock of the header, shared by every page.
 *
 * Load it in <head>, before any CSS is painted, with the themes the page has:
 *   <script src="../shared/header.js" data-themes="light dark cb"></script>
 * The theme comes from, in order: ?theme= in the URL, the visitor's last choice (shared by
 * every page, like the language) and the system setting. A page without a colour-blind
 * palette shows "cb" as light.
 * Once the page is parsed it wires <button id="theme"> and fills #time and #date, if present.
 */
const Header = (() => {
  const KEY = "plantaDemo.theme";
  const ICON = { light: "☀︎", dark: "☾︎", cb: "👁︎" };
  const themes = (document.currentScript && document.currentScript.dataset.themes || "light dark").split(/\s+/);
  const dark = matchMedia("(prefers-color-scheme: dark)");
  const listeners = [];

  function saved() {
    try { return localStorage.getItem(KEY); } catch (e) { return null; }
  }
  function initial() {
    const asked = new URLSearchParams(location.search).get("theme");
    if (themes.includes(asked)) return asked;
    const last = saved();
    if (last) return themes.includes(last) ? last : "light";
    return dark.matches ? "dark" : "light";
  }

  let theme = initial();
  document.documentElement.dataset.theme = theme;

  function next() { return themes[(themes.indexOf(theme) + 1) % themes.length]; }

  function label() {
    const button = document.getElementById("theme");
    if (!button) return;
    button.textContent = ICON[theme];
    button.title = I18N.t("themeHint", { now: I18N.t("theme." + theme), next: I18N.t("theme." + next()) });
    button.setAttribute("aria-label", button.title);
  }

  function set(value, remember) {
    theme = value;
    document.documentElement.dataset.theme = theme;
    if (remember) { try { localStorage.setItem(KEY, theme); } catch (e) { /* ignore */ } }
    label();
    listeners.forEach(fn => fn(theme));
  }

  function tick() {
    const time = document.getElementById("time"), date = document.getElementById("date");
    if (!time) return;
    const now = new Date(), dd = n => String(n).padStart(2, "0");
    time.textContent = `${dd(now.getHours())}:${dd(now.getMinutes())}:${dd(now.getSeconds())}`;
    if (date) date.textContent = new Intl.DateTimeFormat(I18N.locale(), { weekday: "short", day: "numeric", month: "short" }).format(now);
  }

  document.addEventListener("DOMContentLoaded", () => {
    I18N.add({
      es: { "theme.light": "Claro", "theme.dark": "Nocturno", "theme.cb": "Daltónico", themeHint: "{now} · pulsa para {next}" },
      en: { "theme.light": "Light", "theme.dark": "Night", "theme.cb": "Colour-blind", themeHint: "{now} · click for {next}" },
    });
    const button = document.getElementById("theme");
    if (button) button.addEventListener("click", () => {
      set(next(), true);
      button.classList.remove("spin"); void button.offsetWidth; button.classList.add("spin");
    });
    label();
    tick();
    setInterval(tick, 1000);
    I18N.onChange(() => { label(); tick(); });
  });

  // With no saved choice, follow the system when it switches between light and dark.
  dark.addEventListener("change", () => { if (!saved()) set(dark.matches ? "dark" : "light", false); });

  return {
    onChange(fn) { listeners.push(fn); },
    get theme() { return theme; },
  };
})();
