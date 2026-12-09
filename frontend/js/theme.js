// Themes: one place that knows every look the app can wear and how to switch between them.
//   bauhaus  – Tuan's Bauhaus UI (default)
//   regular  – the original rounded UI
//   simple   – the plain, form-based UI on its own page (/simple/index.html); opened from the menu, never auto-redirected to
// "bauhaus" and "regular" are the same app with a different stylesheet, graph style and palette,
// so they switch live. "simple" is a separate page, so choosing it navigates there (and back).
// This module has no imports and touches the DOM only inside functions, so any page can load it.

export const THEMES = Object.freeze([
    {value: "bauhaus", label: "Bauhaus"},
    {value: "regular", label: "Regular"},
    {value: "simple", label: "Simple"},
]);

export const DEFAULT_THEME = "bauhaus";
export const THEME_KEY = "ctplanner.theme";
export const SIMPLE_URL = "/simple/index.html"; // web_app.py serves files only, not directory indexes
export const MAIN_URL = "/";

const CSS_THEMES = ["bauhaus", "regular"];

export const cssHref = (name) => `/themes/${CSS_THEMES.includes(name) ? name : DEFAULT_THEME}.css`;

/** Per-theme colours and graph tuning shared with the Three.js renderer. */
const PALETTES = Object.freeze({
    bauhaus: {
        groups: ["#1a4fd6", "#d92b2b", "#f0a800", "#111111", "#6b6b69", "#0f2f80", "#8c1c1c", "#8a6d00"],
        status: {
            passed: "#1a4fd6",
            failed: "#d92b2b",
            scheduled: "#f0a800",
            unselected: "#111111",
            unavailable: "#6b6b69",
            critical: "#d92b2b"
        },
        fitPadding: 80,
        fitLabel: "FIT",
    },
    regular: {
        groups: ["#3157d5", "#20a86b", "#f0a43a", "#d54a7a", "#8a56d6", "#2aa1b8", "#7a8a2e", "#c4572b"],
        status: {
            passed: "#20a86b",
            failed: "#d92b2b",
            scheduled: "#3157d5",
            unselected: "#8fa3e8",
            unavailable: "#abb5ca",
            critical: "#f0a43a"
        },
        fitPadding: 40,
        fitLabel: "⛲",
    },
});

export function getTheme() {
    let name = null;
    try {
        name = localStorage.getItem(THEME_KEY);
    } catch { /* storage blocked */
    }
    return name && CSS_THEMES.includes(name) ? name : DEFAULT_THEME; // "simple" is never remembered
}

/** The theme the main page is drawn in ("simple" is a different page, so it falls back). */
export const getCssTheme = () => {
    const name = getTheme();
    return CSS_THEMES.includes(name) ? name : DEFAULT_THEME;
};

export const palette = () => PALETTES[getCssTheme()];

export function saveTheme(name) {
    if (!CSS_THEMES.includes(name)) return; // Simple is a page you go to, not a saved look
    try {
        localStorage.setItem(THEME_KEY, name);
    } catch { /* storage blocked: lasts until reload */
    }
}

/** Swap the stylesheet without a flash: the old one stays until the new one has loaded. */
export function applyCssTheme(name) {
    const next = CSS_THEMES.includes(name) ? name : DEFAULT_THEME;
    document.documentElement.dataset.theme = next;
    const current = document.getElementById("themeCss");
    if (current && current.getAttribute("href") === cssHref(next)) return Promise.resolve();
    return new Promise((resolve) => {
        const link = document.createElement("link");
        link.rel = "stylesheet";
        link.href = cssHref(next);
        link.addEventListener("load", () => {
            current?.remove();
            link.id = "themeCss";
            resolve();
        }, {once: true});
        link.addEventListener("error", () => resolve(), {once: true});
        if (current) current.after(link);
        else document.head.append(link);
    });
}
