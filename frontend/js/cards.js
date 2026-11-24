import { el } from "./dom.js";
import { formatReasons } from "./reasons.js";
import { groupByCategory, shortCategory, statusOf, termPlacements, usedTerms } from "./model.js";

function createBand(title, dataset, extraClass = "") {
  const grid = el("div", { class: "category-course-grid" });
  const section = el("section", { class: ["category-band", extraClass], dataset }, [
    el("h2", { class: "category-title", text: title }),
    grid,
  ]);
  return { section, grid };
}

const PIN_ICON =
  '<svg viewBox="0 0 16 16" width="14" height="14" fill="currentColor" aria-hidden="true">' +
  '<path d="M9.8 1.4 14.6 6.2l-1.2.5-2.3 2.3.3 3.4-.9.9L7 10.2l-3.9 3.9-.9-.9L6.1 9.3 2.7 5.9l.9-.9 3.4.3 2.3-2.3z"/></svg>';

function createPinButton(course, term, pinned) {
  const label = pinned ? `Unpin ${course.id}` : `Pin ${course.id} to term ${term}`;
  const button = el("button", { class: "pin-btn", attrs: { type: "button", "aria-pressed": String(pinned), "aria-label": label, title: label } });
  button.innerHTML = PIN_ICON; // static markup, no data interpolated
  return button;
}

/**
 * `term` is the term this card stands for: the course's own term, or the band it sits in
 * for a not-selected course (pinning there asks the solver to take it in that term).
 * `pinned` is true when the solver was told to keep the course in that term.
 */
export function createCard(course, { term = course.term, pinned = false } = {}) {
  const status = statusOf(course);
  const pinnable = term && (status === "scheduled" || status === "unselected");
  const tooltip = formatReasons(course.reasons).join("\n");
  return el(
    "article",
    {
      class: ["course-card", status, course.critical && "critical", pinned && "pinned"],
      dataset: { id: course.id, term: term || "" },
      attrs: tooltip ? { title: tooltip } : {},
    },
    [
      ...(pinnable ? [createPinButton(course, term, pinned)] : []),
      el("span", { class: "code", text: course.id }),
      el("h3", { text: course.name }),
      el("div", { class: "course-meta" }, [el("strong", { text: `${course.credits} TC` })]),
      el("ul", { class: "course-reasons" }, formatReasons(course.reasons).map((text) => el("li", { text }))),
    ],
  );
}

export function renderCategoryView(container, courses, pins = {}) {
  const bands = [...groupByCategory(courses)].map(([groupId, items]) => {
    const { section, grid } = createBand(shortCategory(groupId), { group: groupId });
    // not-selected courses have no single term here; they are pinned from the term view
    grid.append(...items.map((course) => createCard(course, { pinned: pins[course.id] === course.term, term: statusOf(course) === "unselected" ? null : course.term })));
    return section;
  });
  container.replaceChildren(...bands);
}

export function renderTermView(container, courses, pins = {}) {
  const grids = new Map();
  const bands = usedTerms(courses).map((term) => {
    const { section, grid } = createBand(`TERM ${term}`, { term }, "term-band");
    grids.set(term, grid);
    return section;
  });
  for (const { course, term } of termPlacements(courses, new Set(grids.keys()))) {
    grids.get(term).append(createCard(course, { term, pinned: pins[course.id] === term }));
  }
  container.replaceChildren(...bands);
}
