export const $ = (selector, root = document) => root.querySelector(selector);

/**
 * Build an element without innerHTML, so text is never parsed as markup.
 * `class` may be a string or an array (falsy entries are dropped).
 * @param {string} tag
 * @param {{class?: string | Array<string | false | null | undefined>, dataset?: Record<string, string | number>, attrs?: Record<string, unknown>, text?: string}} [options]
 * @param {Array<Node | string>} [children]
 */
export function el(tag, {class: cls, dataset, attrs, text} = {}, children = []) {
    const node = document.createElement(tag);
    if (cls) node.className = Array.isArray(cls) ? cls.filter(Boolean).join(" ") : cls;
    for (const [key, value] of Object.entries(dataset ?? {})) node.dataset[key] = String(value);
    for (const [key, value] of Object.entries(attrs ?? {})) node.setAttribute(key, String(value));
    if (text != null) node.textContent = text;
    node.append(...children);
    return node;
}
