import { el } from "./dom.js";
import { formatReasons } from "./reasons.js";
import {
  groupByCategory,
  shortCategory,
  statusOf,
  termPlacements,
  usedTerms,
} from "./model.js";

const MARKER_LABELS = {
  passed: "Passed",
  failed: "Failed",
  scheduled: "Scheduled",
  unselected: "Not selected",
  unavailable: "Unavailable",
  critical: "Critical path",
};

function createBand(title, dataset, extraClass = "") {
  const grid = el("div", { class: "category-course-grid" });
  const section = el(
    "section",
    { class: ["category-band", extraClass], dataset },
    [el("h2", { class: "category-title", text: title }), grid],
  );
  return { section, grid };
}

const makeSvgTemplate = (markup) => {
  const tpl = document.createElement("template");
  tpl.innerHTML = markup;
  return tpl.content.firstElementChild;
};

const PIN_ICON_NODE = makeSvgTemplate(
  '<svg viewBox="0 0 16 16" width="14" height="14" fill="currentColor" aria-hidden="true">' +
  '<path d="M9.8 1.4 14.6 6.2l-1.2.5-2.3 2.3.3 3.4-.9.9L7 10.2l-3.9 3.9-.9-.9L6.1 9.3 2.7 5.9l.9-.9 3.4.3 2.3-2.3z"/></svg>',
);

const EXCLUDE_ICON_NODE = makeSvgTemplate(
  '<svg viewBox="0 0 16 16" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true">' +
  '<path d="M3 3l10 10M13 3L3 13"/></svg>',
);

function createPinButton(course, term, pinned) {
  const label = pinned
    ? `Unpin ${course.id}`
    : `Pin ${course.id}${term ? ` to term ${term}` : ""}`;
  return el("button", {
    class: "pin-btn",
    attrs: {
      type: "button",
      "aria-pressed": String(pinned),
      "aria-label": label,
      title: label,
    },
  }, [PIN_ICON_NODE.cloneNode(true)]);
}

function createExcludeButton(course, term, excluded) {
  const label = excluded
    ? `Bỏ cấm ${course.id}`
    : `Bỏ ${course.id}${term ? ` ở kỳ ${term}` : " khỏi CTĐT"}`;
  return el("button", {
    class: ["exclude-btn", excluded && "active"],
    attrs: {
      type: "button",
      "aria-pressed": String(excluded),
      "aria-label": label,
      title: label,
    },
  }, [EXCLUDE_ICON_NODE.cloneNode(true)]);
}

/**
 * `term` is the term this card stands for: the course's own term, or the band it sits in
 * for a not-selected course (pinning there asks the solver to take it in that term).
 * `pinned` is true when the solver was told to keep the course in that term.
 * `showPin` controls whether the pin button/badge should be rendered.
 * `excluded` is true if the course is excluded in this term or globally.
 */
export function createCard(
  course,
  {
    term = course.term,
    pinned = false,
    showPin = true,
    excluded = false,
    showExclude = true,
    visible = false,
    isFailedAttempt = false,
  } = {},
) {
  const status = isFailedAttempt ? "failed" : statusOf(course);
  const pinnable = !isFailedAttempt && showPin && status !== "passed" && status !== "unavailable";
  const excludable = !isFailedAttempt && showExclude && status !== "passed";
  const reasons = isFailedAttempt
    ? [`Failed in term ${course.failed_term}${course.term ? ` · Retake in term ${course.term}` : ""}.`]
    : formatReasons(course.reasons);
  const tooltip = reasons.join("\n");
  const offered = (course.offered_terms || []).join(",");
  // One marker per card, as in the graph: critical overrides the status until passed.
  const marker = isFailedAttempt ? "failed" : (course.critical && status !== "passed" ? "critical" : status);
  const actions = [
    ...(excludable ? [createExcludeButton(course, term, excluded)] : []),
    ...(pinnable ? [createPinButton(course, term, pinned)] : []),
  ];
  const failedBadge = isFailedAttempt
    ? el("span", { class: "failed-badge", text: "Failed" })
    : course.failed
      ? el("span", {
          class: "failed-badge",
          text: course.failed_term ? `Retake (T${course.failed_term})` : "Retake",
        })
      : null;
  return el(
    "article",
    {
      class: [
        "course-card",
        status,
        !isFailedAttempt && course.critical && "critical",
        !isFailedAttempt && course.failed && "retake",
        pinned && "pinned",
        course.guessed && "guessed",
        course.settled && "settled",
        excluded && "excluded",
        visible && "visible",
      ],
      dataset: { id: course.id, term: term || course.term || "", offered },
      attrs: tooltip ? { title: tooltip } : {},
    },
    [
      ...(actions.length
        ? [el("div", { class: "card-actions" }, actions)]
        : []),
      el("i", {
        class: ["status-swatch", "card-status", marker],
        attrs: { role: "img", "aria-label": MARKER_LABELS[marker] || marker },
      }),
      el("span", { class: "code", text: course.id }),
      el("h3", { text: course.name }),
      el("div", { class: "course-meta" }, [
        ...(failedBadge ? [failedBadge] : []),
        el("strong", { text: `${course.credits} TC` }),
      ]),
      el(
        "ul",
        { class: "course-reasons" },
        reasons.map((text) => el("li", { text })),
      ),
    ],
  );
}

export function renderCategoryView(
  container,
  courses,
  pins = {},
  excludes = [],
  { visible = false } = {},
) {
  const excludeSet = new Set(excludes);
  const bands = [...groupByCategory(courses)].map(([groupId, items]) => {
    const { section, grid } = createBand(shortCategory(groupId), {
      group: groupId,
    });
    // In category view, pinning and excluding is enabled for all unpassed courses!
    grid.append(
      ...items.map((course) => {
        const isPinned = course.id in pins;
        const term = isPinned ? pins[course.id] : course.term || null;
        const isExcluded = excludeSet.has(course.id);
        return createCard(course, {
          pinned: isPinned,
          term,
          showPin: true,
          excluded: isExcluded,
          showExclude: true,
          visible,
        });
      }),
    );
    return section;
  });
  container.replaceChildren(...bands);
}

export function createAddCourseCard(term) {
  return el(
    "article",
    {
      class: ["course-card", "add-course-card"],
      dataset: { term },
      attrs: { role: "button", tabindex: "0", "aria-label": `Thêm môn` },
    },
    [
      el("div", { class: "add-course-icon-wrap" }, [
        el("span", { class: "add-course-plus", text: "+" }),
      ]),
      el("h3", { class: "add-course-title", text: `Thêm môn` }),
      el("p", {
        class: "add-course-desc",
        text: "Chọn môn mở lớp trong kỳ này",
      }),
    ],
  );
}

export function renderTermView(
  container,
  courses,
  pins = {},
  excludes = [],
  { includeUnselected = true, visible = false } = {},
) {
  const excludeSet = new Set(excludes);
  const grids = new Map();
  const maxPastTerm = Math.max(
    ...courses.filter((c) => c.passed).map((c) => c.term || 0),
    ...courses.filter((c) => c.failed).map((c) => c.failed_term || 0),
    0,
  );
  const bands = usedTerms(courses).map((term) => {
    const { section, grid } = createBand(`TERM ${term}`, { term }, "term-band");
    grids.set(term, grid);
    return section;
  });
  for (const { course, term, isFailedAttempt } of termPlacements(
    courses,
    new Set(grids.keys()),
    { includeUnselected },
  )) {
    const isPinned = !isFailedAttempt && pins[course.id] === term;
    const isExcluded = !isFailedAttempt && excludeSet.has(`${course.id}:${term}`);
    // In term view, ONLY show pin badge if this course is currently pinned by user
    grids.get(term).append(
      createCard(course, {
        term,
        pinned: isPinned,
        showPin: isPinned,
        excluded: isExcluded,
        showExclude: !isFailedAttempt,
        visible,
        isFailedAttempt,
      }),
    );
  }
  for (const [term, grid] of grids.entries()) {
    if (term > maxPastTerm) {
      grid.append(createAddCourseCard(term));
    }
  }
  container.replaceChildren(...bands);
}
