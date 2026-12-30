export const PLAN_EXPORT_FORMAT = "hcmus-ct-planner-plan";
export const PLAN_EXPORT_VERSION = 1;

/** @typedef {import("./types").Course} Course */
/** @typedef {import("./types").PlannerData} PlannerData */

function splitParamTokens(raw) {
    return String(raw || "")
        .split(/[;,]/)
        .map((s) => s.trim())
        .filter(Boolean);
}

/** @param {PlannerData | null | undefined} data */
export function buildScheduleTerms(data) {
    const courses = data?.courses || [];
    const byTerm = new Map();
    const pushItem = (term, item) => {
        if (!byTerm.has(term)) byTerm.set(term, []);
        byTerm.get(term).push(item);
    };

    for (const c of courses) {
        const displayCode = c.display_id || c.id;
        if (c.failed && c.failed_term) {
            pushItem(c.failed_term, {
                ma_mon: displayCode,
                ten_mon: c.name,
                tin_chi: c.credits,
                nhom: c.group_id,
                trang_thai: "failed",
            });
        }
        if (c.term) {
            pushItem(c.term, {
                ma_mon: displayCode,
                ten_mon: c.name,
                tin_chi: c.credits,
                nhom: c.group_id,
                trang_thai: c.passed ? "passed" : c.failed ? "retake" : "scheduled",
            });
        }
    }

    return [...byTerm.entries()]
        .sort(([a], [b]) => a - b)
        .map(([term, list]) => {
            list.sort((a, b) => a.ma_mon.localeCompare(b.ma_mon));
            const tongTinChi = list
                .filter((item) => item.trang_thai !== "failed")
                .reduce((sum, item) => sum + (Number(item.tin_chi) || 0), 0);
            return {
                hoc_ky: term,
                tong_tin_chi: tongTinChi,
                so_luong_mon: list.length,
                danh_sach_mon: list,
            };
        });
}

/**
 * @param {PlannerData} data
 * @param {string} [search]
 */
export function buildPlanExportPayload(data, search = window.location.search) {
    const url = new URLSearchParams(search);
    const limits = data?.limits || {};
    const courses = data?.courses || [];

    const completed = {};
    const failed = {};
    let passedCredits = 0;
    let failedCredits = 0;
    let plannedCredits = 0;

    for (const c of courses) {
        if (c.passed && c.term) {
            completed[c.id] = c.term;
            passedCredits += Number(c.credits) || 0;
        } else if (c.term) {
            plannedCredits += Number(c.credits) || 0;
        }
        if (c.failed) {
            failed[c.id] = c.failed_term || 1;
            failedCredits += Number(c.credits) || 0;
        }
    }

    const excludeTokens = [...(limits.excluded_courses || [])];
    for (const [cid, terms] of Object.entries(limits.term_excluded_courses || {})) {
        for (const t of terms || []) excludeTokens.push(`${cid}:${t}`);
    }
    const urlIncludes = splitParamTokens(url.get("include") || url.get("included"));

    const numOpt = (key) => {
        const raw = url.get(key);
        if (raw === null || raw === "") return undefined;
        const n = Number(raw);
        return Number.isFinite(n) ? n : undefined;
    };

    const params = {
        case: String(data?.case_id ?? url.get("case") ?? "2"),
        program: url.get("program") || "clc",
        cohort: data?.cohort ?? numOpt("cohort"),
        major: limits.major || url.get("major") || url.get("cn") || "cntt",
        terms: limits.terms ?? numOpt("terms"),
        terms_per_year: limits.terms_per_year ?? numOpt("tpy") ?? numOpt("terms_per_year"),
        min: limits.min_credits ?? numOpt("min"),
        max: limits.max_credits ?? numOpt("max"),
        fast_track: Boolean(limits.fast_track),
        c_ideal: numOpt("c_ideal") ?? numOpt("C_ideal"),
        m1: numOpt("m1") ?? numOpt("M1"),
        m2: numOpt("m2") ?? numOpt("M2"),
        w1: numOpt("w1"),
        w2: numOpt("w2"),
        completed,
        failed,
        pin: {...(limits.pinned_courses || {})},
        exclude: [...new Set(excludeTokens)],
        include: urlIncludes,
    };

    for (const k of Object.keys(params)) {
        if (params[k] === undefined) delete params[k];
    }

    const schedule = buildScheduleTerms(data);
    const futureTerms = schedule.filter((t) =>
        t.danh_sach_mon.some((m) => m.trang_thai === "scheduled" || m.trang_thai === "retake"),
    ).length;

    return {
        format: PLAN_EXPORT_FORMAT,
        version: PLAN_EXPORT_VERSION,
        exported_at: new Date().toISOString(),
        case_id: params.case,
        case_name: data?.case_name || "",
        cohort: params.cohort ?? null,
        major: params.major,
        status: data?.status || "UNKNOWN",
        params,
        summary: {
            total_terms_with_courses: schedule.length,
            future_scheduled_terms: futureTerms,
            total_earned_after_plan: passedCredits + plannedCredits,
            passed_credits: passedCredits,
            planned_credits: plannedCredits,
            failed_credits: failedCredits,
        },
        lo_trinh_theo_hoc_ky: schedule,
    };
}

function extractScheduleMap(parsed) {
    const map = new Map();
    const terms = parsed?.lo_trinh_theo_hoc_ky;
    if (!Array.isArray(terms)) return null;

    for (const termEntry of terms) {
        const termNum = Number(termEntry?.hoc_ky ?? termEntry?.term);
        if (!Number.isInteger(termNum) || termNum < 1) continue;
        const list = termEntry?.danh_sach_mon ?? termEntry?.courses ?? [];
        if (!Array.isArray(list)) continue;
        for (const item of list) {
            const cid = String(item?.ma_mon ?? item?.course_id ?? item?.id ?? "").trim();
            const status = String(item?.trang_thai ?? item?.status ?? "").toLowerCase();
            if (!cid || status === "failed") continue;
            map.set(cid, termNum);
        }
    }
    return map;
}

export function parseExportedPlan(parsed) {
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) return null;
    const isTagged = parsed.format === PLAN_EXPORT_FORMAT;
    const hasParamsShape =
        parsed.params &&
        typeof parsed.params === "object" &&
        !Array.isArray(parsed.params) &&
        ("major" in parsed.params || "min" in parsed.params || "lo_trinh_theo_hoc_ky" in parsed);
    if (!isTagged && !hasParamsShape) return null;

    return {
        caseName: parsed.case_name || "",
        major: parsed.major || parsed.params?.major || "",
        cohort: parsed.cohort ?? parsed.params?.cohort ?? null,
        exportedAt: parsed.exported_at || "",
        params: {...(parsed.params || {})},
        scheduleMap: extractScheduleMap(parsed),
    };
}

/**
 * Overlay the saved term placements directly onto the fresh backend payload so that
 * re-importing a plan always reproduces the exact exported roadmap without creating fake pins.
 * @param {PlannerData} data
 * @param {{scheduleMap?: Map<string, number>}} savedPlan
 */
export function applySavedScheduleOverlay(data, savedPlan) {
    const rawScheduleMap = savedPlan?.scheduleMap;
    if (!data?.courses?.length || !(rawScheduleMap instanceof Map)) {
        return {
            data,
            hasSavedSchedule: false,
            missingCourses: [],
            unofferedCourses: [],
            diffCount: 0,
        };
    }

    const aliasToId = new Map();
    for (const c of data.courses) {
        aliasToId.set(c.id, c.id);
        if (c.display_id) aliasToId.set(c.display_id, c.id);
        for (const a of c.aliases || []) aliasToId.set(a, c.id);
    }
    const scheduleMap = new Map();
    for (const [courseId, term] of rawScheduleMap) {
        const raw = String(courseId);
        scheduleMap.set(aliasToId.get(raw) || raw, Number(term));
    }
    const knownIds = new Set(data.courses.map((c) => c.id));
    const missingCourses = [...scheduleMap.keys()].filter((cid) => !knownIds.has(cid));
    const unofferedCourses = [];
    let diffCount = 0;

    const nextCourses = data.courses.map((course) => {
        if (course.passed) return course;

        const origTerm = course.term ?? null;
        const savedTerm = scheduleMap.has(course.id) ? scheduleMap.get(course.id) : null;
        if (savedTerm !== origTerm) diffCount++;

        if (savedTerm !== null) {
            if (Array.isArray(course.offered_terms) && course.offered_terms.indexOf(savedTerm) === -1) {
                unofferedCourses.push(`${course.id} (T${savedTerm})`);
            }
            const nextReasons = [];
            if (course.failed && course.failed_term) {
                nextReasons.push({code: "retake_failed", term: course.failed_term});
            }
            if (savedTerm !== origTerm) {
                nextReasons.push({code: "restored_from_plan", saved_term: savedTerm});
            } else if (Array.isArray(course.reasons)) {
                for (const r of course.reasons) {
                    if (r.code !== "retake_failed") nextReasons.push(r);
                }
            }
            return {
                ...course,
                term: savedTerm,
                status: "scheduled",
                reasons: nextReasons,
            };
        }

        const nextStatus = course.offered_terms?.length ? "unselected" : "unavailable";
        if (origTerm === null && course.status === nextStatus) return course;

        const nextReasons = [];
        if (course.failed && course.failed_term) {
            nextReasons.push({code: "retake_failed", term: course.failed_term});
        }
        nextReasons.push({code: "restored_unselected"});
        return {
            ...course,
            term: null,
            status: nextStatus,
            critical: false,
            reasons: nextReasons,
        };
    });

    const timelineMap = new Map();
    const maxTerm = Math.max(
        data.limits?.terms || 0,
        ...nextCourses.map((c) => c.term || 0),
        0,
    );
    for (let t = 1; t <= maxTerm; t++) {
        timelineMap.set(t, {term: t, credits: 0, courses: []});
    }
    for (const c of nextCourses) {
        if (!c.term) continue;
        const entry = timelineMap.get(c.term);
        if (!entry) continue;
        entry.credits += Number(c.credits) || 0;
        entry.courses.push({
            id: c.id,
            name: c.name,
            credits: c.credits,
            group_id: c.group_id,
        });
    }

    return {
        data: {
            ...data,
            courses: nextCourses,
            timeline: [...timelineMap.values()],
            unselected_courses: nextCourses
                .filter((c) => !c.passed && !c.term)
                .map((c) => c.id),
        },
        hasSavedSchedule: true,
        missingCourses,
        unofferedCourses,
        diffCount,
    };
}

/**
 * @param {PlannerData} data
 * @param {string} search
 * @param {Record<string, number>} [pins]
 */
export async function meetsCurrentRules(data, search, pins = {}) {
    if (!["FEASIBLE", "OPTIMAL"].includes(data.status)) return false;
    const placements = new Map(data.courses.filter((c) => c.term != null).map((c) => [c.id, c.term]));
    if (Object.entries(pins).some(([id, term]) => placements.get(id) !== Number(term))) return false;

    const scheduled = data.courses.filter((c) => !c.passed && c.term != null);
    const query = new URLSearchParams(search);
    const required = {...pins, ...Object.fromEntries(scheduled.map((c) => [c.id, c.term]))};
    query.set("pin", Object.entries(required).map(([id, term]) => `${id}:${term}`).join(","));
    try {
        const response = await fetch(`/api/run?${query}`);
        if (!response.ok) return false;
        const checked = await response.json();
        if (!["FEASIBLE", "OPTIMAL"].includes(checked.status)) return false;
        const future = checked.courses.filter((c) => !c.passed && c.term != null);
        return future.length === scheduled.length && future.every((c) => required[c.id] === c.term);
    } catch {
        return false;
    }
}

export function buildSearchFromPlanParams(params = {}) {
    const q = new URLSearchParams();
    const formatTermMap = (obj) =>
        Object.entries(obj || {})
            .sort(([a], [b]) => a.localeCompare(b))
            .map(([id, term]) => `${id}:${term}`)
            .join(",");

    if (params.case != null && params.case !== "") q.set("case", String(params.case));
    if (params.program) q.set("program", String(params.program));
    if (params.cohort != null && params.cohort !== "") q.set("cohort", String(params.cohort));
    if (params.major) q.set("major", String(params.major));
    if (params.terms != null) q.set("terms", String(params.terms));
    if (params.terms_per_year != null) q.set("tpy", String(params.terms_per_year));
    if (params.min != null) q.set("min", String(params.min));
    if (params.max != null) q.set("max", String(params.max));
    if (params.fast_track) q.set("fast_track", "1");

    for (const key of ["c_ideal", "m1", "m2", "w1", "w2"]) {
        if (params[key] != null && params[key] !== "") q.set(key, String(params[key]));
    }

    const completedStr = formatTermMap(params.completed);
    if (completedStr) q.set("completed", completedStr);
    const failedStr = formatTermMap(params.failed);
    if (failedStr) q.set("failed", failedStr);
    const pinStr = formatTermMap(params.pin);
    if (pinStr) q.set("pin", pinStr);

    if (Array.isArray(params.exclude) && params.exclude.length) {
        q.set("exclude", params.exclude.join(","));
    }
    if (Array.isArray(params.include) && params.include.length) {
        q.set("include", params.include.join(","));
    }

    const s = q.toString();
    return s ? `?${s}` : "";
}

function downloadTextFile(filename, content, mimeType = "application/json;charset=utf-8") {
    const blob = new Blob([content], {type: mimeType});
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/**
 * @param {PlannerData} data
 * @param {string} [search]
 */
export function savePlanFile(data, search = window.location.search) {
    const cohort = data.cohort ? `-k${data.cohort}` : "";
    const filename = `plan-${data.limits?.major || "plan"}${cohort}.json`;
    downloadTextFile(filename, JSON.stringify(buildPlanExportPayload(data, search), null, 2));
    return filename;
}
