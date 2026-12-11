// The gear button's panel. The panel itself is a native [popover] in index.html (open, close, Escape,
// click-outside, placement and the two-language labels are HTML and CSS); this only applies the
// two choices.
import {setPageLanguage} from "./translate.js";
import {getLang, setLang} from "../simple/i18n.js"; // one language choice shared by every look

const REOPEN_KEY = "ctplanner.settingsOpen"; // set while a theme change moves to another page

export function initSettings({getTheme, onTheme, onLanguage = setPageLanguage}) {
    const panel = document.getElementById("settingsPanel");
    if (!panel) return;
    const language = panel.querySelector("#languageSelect");
    const theme = panel.querySelector("#themeSelect");

    language.value = getLang();
    theme.value = getTheme();

    language.addEventListener("change", () => {
        setLang(language.value);
        onLanguage(language.value);
    });
    theme.addEventListener("change", async () => {
        const leavesPage = theme.value === "simple" || getTheme() === "simple";
        if (leavesPage) {
            try {
                sessionStorage.setItem(REOPEN_KEY, "1");
            } catch { /* storage blocked: the panel just closes */
            }
        }
        await onTheme(theme.value);
    });

    setLang(getLang());
    onLanguage(getLang());

    let reopen = false;
    try {
        reopen = sessionStorage.getItem(REOPEN_KEY) === "1";
        sessionStorage.removeItem(REOPEN_KEY);
    } catch { /* ignore */
    }
    if (reopen) panel.showPopover();
}
