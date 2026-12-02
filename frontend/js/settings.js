// The gear button on every page: language and theme in one place.
import { el } from "./dom.js";
import { setPageLanguage } from "./translate.js";
import { getLang, setLang } from "../simple/i18n.js"; // one language choice shared by every look

const LABELS = {
  vi: { title: "Cài đặt", language: "Ngôn ngữ", theme: "Giao diện" },
  en: { title: "Settings", language: "Language", theme: "Interface" },
};

const REOPEN_KEY = "ctplanner.settingsOpen"; // set while a theme change moves to another page

export function initSettings({ themes, getTheme, onTheme, onLanguage = setPageLanguage }) {
  const button = document.getElementById("settingsBtn");
  if (!button) return;

  const title = el("strong");
  const languageLabel = el("span");
  const themeLabel = el("span");
  const language = el("select", {}, [
    el("option", { attrs: { value: "vi" }, text: "Tiếng Việt" }),
    el("option", { attrs: { value: "en" }, text: "English" }),
  ]);
  const theme = el("select", {}, themes.map((t) => el("option", { attrs: { value: t.value }, text: t.label })));
  const panel = el("div", { class: "settings-panel", attrs: { role: "dialog", "data-no-translate": "" } }, [
    title,
    el("label", {}, [languageLabel, language]),
    el("label", {}, [themeLabel, theme]),
  ]);
  panel.hidden = true;
  document.body.append(panel);

  function relabel() {
    const words = LABELS[getLang()] ?? LABELS.vi;
    title.textContent = words.title;
    languageLabel.textContent = words.language;
    themeLabel.textContent = words.theme;
    button.title = words.title;
    button.setAttribute("aria-label", words.title);
    panel.setAttribute("aria-label", words.title);
  }

  function toggle(open) {
    panel.hidden = !open;
    button.setAttribute("aria-expanded", String(open));
    if (!open) return;
    language.value = getLang();
    theme.value = getTheme();
    language.focus();
    place();
  }

  function place() {
    const box = button.getBoundingClientRect();
    panel.style.top = `${box.bottom + 8}px`;
    panel.style.right = `${Math.max(8, document.documentElement.clientWidth - box.right)}px`;
  }

  button.addEventListener("click", () => toggle(panel.hidden));
  language.addEventListener("change", () => {
    setLang(language.value);
    onLanguage(language.value);
    relabel();
  });
  theme.addEventListener("change", async () => {
    const leavesPage = theme.value === "simple" || getTheme() === "simple";
    if (leavesPage) {
      try { sessionStorage.setItem(REOPEN_KEY, "1"); } catch { /* storage blocked: the panel just closes */ }
    }
    await onTheme(theme.value);
    if (!leavesPage) { place(); theme.focus(); } // the button moves with the new stylesheet
  });
  document.addEventListener("click", (e) => {
    if (!panel.hidden && !panel.contains(e.target) && !button.contains(e.target)) toggle(false);
  });
  window.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !panel.hidden) { toggle(false); button.focus(); }
  });
  window.addEventListener("resize", () => toggle(false));

  setLang(getLang());
  relabel();
  onLanguage(getLang());

  let reopen = false;
  try {
    reopen = sessionStorage.getItem(REOPEN_KEY) === "1";
    sessionStorage.removeItem(REOPEN_KEY);
  } catch { /* ignore */ }
  if (reopen) {
    toggle(true);
    theme.focus();
    window.addEventListener("load", place, { once: true }); // fonts and styles may still move the button
  }
}
