// Pure helpers that derive view data from the API payload.
import { CATEGORY_LABELS } from "./config.js";
import { palette } from "./theme.js";

export const hasTerm = (course) => Boolean(course.term);
export const groupOf = (course) => course.group_id || "Other";

/** "passed" | "scheduled" | "unselected" | "unavailable" (decided by the backend). */
export function statusOf(course) {
  return course.status ?? (course.passed ? "passed" : hasTerm(course) ? "scheduled" : "unavailable");
}

export const statusColorOf = (course) => palette().status[statusOf(course)];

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
  return { ids, colorOf: (id) => {
    const { groups: colors } = palette();
    return colors[ids.indexOf(id) % colors.length];
  } };
}

/** Terms that hold a scheduled or passed course, latest first. */
export function usedTerms(courses) {
  return [...new Set(courses.filter(hasTerm).map((c) => c.term))].sort((a, b) => b - a);
}

/**
 * Where each course appears in the term view: scheduled/passed courses once in their term,
 * unselected ones once in every later term they are offered (so they can be pinned there). Terms without a band are skipped.
 */
export function termPlacements(courses, bandTerms, { includeUnselected = true } = {}) {
  const placements = [];
  for (const course of courses) {
    const status = statusOf(course);
    if (status === "unavailable") continue; // nothing to show: it cannot be taken in any term
    if (status === "unselected" && !includeUnselected) continue;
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

/**
 * Calculate valid terms for pinning a course based on school offerings and prerequisite completion.
 */
export function getValidPinTerms(courseId, data) {
  if (!data?.courses) return [];
  const course = data.courses.find((c) => c.id === courseId);
  if (!course || !course.offered_terms?.length) return [];

  const courseMap = new Map(data.courses.map((c) => [c.id, c]));
  const prereqIds = (data.edges || [])
    .filter((e) => e.target === courseId)
    .map((e) => e.source);

  let minTerm = course.es || 1;
  for (const pid of prereqIds) {
    const prereq = courseMap.get(pid);
    if (!prereq) continue;
    if (prereq.passed || prereq.term) {
      minTerm = Math.max(minTerm, (prereq.term || 0) + 1);
    }
  }

  return course.offered_terms.filter((term) => term >= minTerm);
}

/**
 * Return all courses eligible to be added to a given term (offered in that term,
 * prerequisites satisfied before that term, not passed, and not already in this term).
 */
export function getEligibleCoursesForTerm(term, data) {
  if (!data?.courses) return [];
  const courseMap = new Map(data.courses.map((c) => [c.id, c]));
  const prereqs = new Map();
  for (const edge of data.edges || []) {
    if (!prereqs.has(edge.target)) prereqs.set(edge.target, []);
    prereqs.get(edge.target).push(edge.source);
  }

  const eligible = [];
  for (const course of data.courses) {
    if (course.passed) continue;
    if (course.term === term) continue;
    if (!course.offered_terms?.includes(term)) continue;

    // Prerequisite check
    const pids = prereqs.get(course.id) || [];
    let valid = true;
    for (const pid of pids) {
      const p = courseMap.get(pid);
      if (!p) continue;
      if (p.passed) {
        if ((p.term || 0) >= term) {
          valid = false;
          break;
        }
      } else if (p.term) {
        if (p.term >= term) {
          valid = false;
          break;
        }
      } else {
        valid = false;
        break;
      }
    }
    if (course.es && term < course.es) {
      valid = false;
    }

    if (valid) {
      eligible.push(course);
    }
  }

  return eligible.sort(
    (a, b) => (a.group_id || "").localeCompare(b.group_id || "") || (a.name || "").localeCompare(b.name || "")
  );
}
