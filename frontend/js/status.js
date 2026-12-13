// The banner (problems) and the pin tray (current pins). Both are plain DOM builders; the
// controller decides when to show them.
import {el} from "./dom.js";
import {groupLabel} from "./model.js";

/**
 * @param {HTMLElement} banner
 * @param {{ title: string, headline?: string, items?: string[], hint?: string, raw?: string,
 *           actions?: { label: string, onClick: () => void }[] }} info
 */
export function showBanner(banner, {title, headline, items = [], hint, raw, actions = []}) {
    const children = [el("strong", {class: "banner-title", text: title})];
    if (headline) children.push(el("p", {class: "banner-headline", text: headline}));
    if (items.length) children.push(el("ul", {}, items.map((text) => el("li", {text}))));
    if (hint) children.push(el("p", {class: "banner-hint", text: hint}));
    if (raw) {
        children.push(el("details", {}, [
            el("summary", {text: "Technical details"}),
            el("pre", {text: raw}),
        ]));
    }
    const buttons = actions.map(({label, onClick}) => {
        const button = el("button", {class: "banner-btn", attrs: {type: "button"}, text: label});
        button.addEventListener("click", onClick);
        return button;
    });
    if (buttons.length) children.push(el("div", {class: "banner-actions"}, buttons));

    banner.replaceChildren(...children);
}

export function hideBanner(banner) {
    banner.replaceChildren(); // an empty banner is hidden by CSS (:empty)
}

function chipTooltip(course) {
    if (!course) return null;
    const parts = [course.name, groupLabel(course.group_id)].filter(Boolean);
    return parts.length ? parts.join("\n") : null;
}

/** One removable chip per pinned course, so a bad pin can always be undone. */
/** `unmet` holds the ids of pins the returned plan does not actually keep. */
export function renderPinTray(tray, pins, {unmet = new Set(), courseById = new Map(), onUnpin, onClear}) {
    const entries = Object.entries(pins);
    if (!entries.length) {
        tray.replaceChildren();
        return;
    }
    const chips = entries.map(([id, term]) => {
        const remove = el("button", {
            attrs: {type: "button", "aria-label": `Unpin ${id}`, title: `Unpin ${id}`},
            text: "×"
        });
        remove.addEventListener("click", () => onUnpin(id));
        const isUnmet = unmet.has(id);
        const tooltip = isUnmet ? "The solver could not keep this pin" : chipTooltip(courseById.get(id));
        return el(
            "span",
            {
                class: ["pin-chip", isUnmet && "unmet"],
                attrs: tooltip ? {title: tooltip} : {}
            },
            [`${id} · term ${term}`, remove],
        );
    });
    const children = [el("span", {class: "pin-tray-label", text: "Pinned"}), ...chips];
    if (entries.length > 1) {
        const clear = el("button", {class: "pin-clear", attrs: {type: "button"}, text: "Clear all"});
        clear.addEventListener("click", onClear);
        children.push(clear);
    }
    tray.replaceChildren(...children);
}

/** One removable chip per excluded course (global or term). */
export function renderExcludeTray(tray, excludes = [], {courseById = new Map(), onUnexclude, onClear}) {
    if (!tray) return;
    if (!excludes.length) {
        tray.replaceChildren();
        return;
    }
    const chips = excludes.map((token) => {
        const isTerm = token.includes(":");
        const [id, term] = isTerm ? token.split(":") : [token, null];
        const label = isTerm ? `${id} · Kỳ ${term}` : `${id} · Toàn khóa`;
        const remove = el("button", {
            attrs: {type: "button", "aria-label": `Bỏ cấm ${id}`, title: `Bỏ cấm ${id}`},
            text: "×",
        });
        remove.addEventListener("click", () => onUnexclude(token));
        const tooltip = chipTooltip(courseById.get(id));
        return el("span", {class: "pin-chip", attrs: tooltip ? {title: tooltip} : {}}, [label, remove]);
    });
    const children = [el("span", {class: "pin-tray-label", text: "Excluded"}), ...chips];
    if (excludes.length > 1) {
        const clear = el("button", {class: "pin-clear", attrs: {type: "button"}, text: "Clear all"});
        clear.addEventListener("click", onClear);
        children.push(clear);
    }
    tray.replaceChildren(...children);
}
