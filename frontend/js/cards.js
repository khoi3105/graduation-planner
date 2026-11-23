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

export function createCard(course) {
  const tooltip = formatReasons(course.reasons).join("\n");
  return el(
    "article",
    {
      class: ["course-card", statusOf(course), course.critical && "critical"],
      dataset: { id: course.id, term: course.term || "" },
      attrs: tooltip ? { title: tooltip } : {},
    },
    [
      el("span", { class: "code", text: course.id }),
      el("h3", { text: course.name }),
      el("div", { class: "course-meta" }, [el("strong", { text: `${course.credits} TC` })]),
    ],
  );
}

export function renderCategoryView(container, courses) {
  const bands = [...groupByCategory(courses)].map(([groupId, items]) => {
    const { section, grid } = createBand(shortCategory(groupId), { group: groupId });
    grid.append(...items.map(createCard));
    return section;
  });
  container.replaceChildren(...bands);
}

export function renderTermView(container, courses) {
  const grids = new Map();
  const bands = usedTerms(courses).map((term) => {
    const { section, grid } = createBand(`TERM ${term}`, { term }, "term-band");
    grids.set(term, grid);
    return section;
  });
  for (const { course, term } of termPlacements(courses, new Set(grids.keys()))) {
    grids.get(term).append(createCard(course));
  }
  container.replaceChildren(...bands);
}
