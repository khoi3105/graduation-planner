// Pure helpers that derive view data from the API payload.
import { CATEGORY_LABELS, GROUP_COLORS, STATUS_COLORS } from "./config.js";

export const hasTerm = (course) => Boolean(course.term);
export const groupOf = (course) => course.group_id || "Other";

/** "passed" | "scheduled" | "unselected" | "unavailable" (decided by the backend). */
export function statusOf(course) {
  return course.status ?? (course.passed ? "passed" : hasTerm(course) ? "scheduled" : "unavailable");
}

export const statusColorOf = (course) => STATUS_COLORS[statusOf(course)];

export function shortCategory(groupId) {
  return CATEGORY_LABELS[groupId] || groupId.replaceAll("_", " ");
}

export function shortName(name) {
  const text = String(name).normalize("NFC");
  return text.length > 42 ? text.slice(0, 40).trimEnd() + "…" : text;
}

/** Map<groupId, course[]>, sorted by group id. */
export function groupByCategory(courses) {
  const groups = new Map();
  for (const course of courses) {
    const key = groupOf(course);
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(course);
  }
  return new Map([...groups].sort(([a], [b]) => a.localeCompare(b)));
}

/** Sorted group ids and a stable colour per group. */
export function describeGroups(courses) {
  const ids = [...new Set(courses.map(groupOf))].sort();
  return { ids, colorOf: (id) => GROUP_COLORS[ids.indexOf(id) % GROUP_COLORS.length] };
}

/** Terms that hold a scheduled or passed course, latest first. */
export function usedTerms(courses) {
  return [...new Set(courses.filter(hasTerm).map((c) => c.term))].sort((a, b) => b - a);
}

/**
 * Where each course appears in the term view: scheduled/passed courses once in their term,
 * unselected ones once in every later term they are offered (so they can be pinned there). Terms without a band are skipped.
 */
export function termPlacements(courses, bandTerms) {
  const placements = [];
  for (const course of courses) {
    const status = statusOf(course);
    if (status === "unavailable") continue; // nothing to show: it cannot be taken in any term
    const terms = status === "unselected" ? course.offered_terms ?? [] : hasTerm(course) ? [course.term] : [];
    for (const term of terms) {
      if (bandTerms.has(term)) placements.push({ course, term });
    }
  }
  return placements;
}

export function summaryText(data) {
  const meta = [];
  if (data.case_name) meta.push(data.case_name);
  if (data.limits?.major) meta.push(data.limits.major.toUpperCase());
  if (data.limits?.max_credits) meta.push(`Max ${data.limits.max_credits} TC`);
  if (data.limits?.fast_track) meta.push("Fast-track");
  return `${data.courses.length} courses` + (meta.length ? ` · ${meta.join(" | ")}` : "");
}
