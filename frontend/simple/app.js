import {buildBookmarkletHref, earliestPortalYear, parseStudiedData} from "../js/importer.js";
import {COHORT_OPTIONS, defaultCohort} from "../js/params.js";
import {getEligibleCoursesForTerm, getValidPinTerms} from "../js/model.js";
import {t, translatePage} from "./i18n.js";
import {MAIN_URL, saveTheme, THEMES} from "../js/theme.js";
import {
  applySavedScheduleOverlay,
  buildSearchFromPlanParams,
  meetsCurrentRules,
  parseExportedPlan,
  savePlanFile
} from "../js/plan_export.js";
import {initPrintView} from "../js/print_view.js";
import {initSettings} from "../js/settings.js";
import {reportParamTiming} from "../js/timing.js";

/** @typedef {import("../js/types").Course} Course */
/** @typedef {import("../js/types").PlannerData} PlannerData */

const getEl = (id) => document.getElementById(id);
const PROGRAM = "clc"; // the only curriculum the team supports
const MAJORS = ["cntt", "ktpm", "khmt", "attt", "httt", "khdl", "cngt", "mmt", "tgmt"];

const state = {
    saved: null,
    failed: null,
    extra: {},
    savedCase: null,
    data: null,
    pins: {},
    excluded: new Set(),
    completed: null,
    open: new Set(),
    busy: false,
    view: location.hash === "#groups" ? "groups" : "terms",
    picking: null,
    error: null,
    openGroups: new Set(location.hash === "#groups" ? ["CN_TC", "DC_TC_TOAN"] : [])
};

const GROUPS = ["DC_LLCT_BB", "DC_KHXH_TC", "DC_TOANTIN_BB", "DC_TC_TOAN", "DC_TC_KHTN", "CSN_BB", "CN_BB", "CN_TC", "CN_TD", "TN_TC"];
const groupName = (id) => (GROUPS.includes(id) ? t("g_" + id) : id);

function el(tag, props = {}, ...kids) {
    const node = Object.assign(document.createElement(tag), props);
    for (const k of kids) if (k != null) node.append(k);
    return node;
}

const reasonText = (r) => t("r_" + r.code, {...r, courses: (r.courses || []).join(", ")});

const STORE_KEY = "ctplanner.v1";
const isOk = (data) => ["OPTIMAL", "FEASIBLE"].includes(data?.status);
const optionalNumber = (id) => {
    const value = getEl(id).value;
    return value === "" ? null : Number(value);
};
const timingParams = () => ({
    terms: optionalNumber("terms"),
    min: optionalNumber("min"),
    max: optionalNumber("max"),
});

// Keep the user's work across reloads. Storage can be blocked or hold bad data, so never trust it.
function persist() {
    try {
        localStorage.setItem(STORE_KEY, JSON.stringify({
            case: getEl("case").value,
            major: getEl("major").value,
            min: getEl("min").value,
            max: getEl("max").value,
            terms: getEl("terms").value,
            pins: state.pins,
            excluded: [...state.excluded],
            completed: state.completed,
            failed: state.failed,
            extra: state.extra,
            cohort: Number(getEl("cohort").value),
            view: state.view,
            saved: state.saved,
        }));
    } catch { /* storage blocked or full: the plan still works, it just won't be remembered */
    }
}

function clearSaved() {
    try {
        localStorage.removeItem(STORE_KEY);
    } catch { /* ignore */
    }
}

function restore() {
    let saved;
    try {
        saved = JSON.parse(localStorage.getItem(STORE_KEY) || "null");
    } catch {
        saved = null;
    }
    if (!saved || typeof saved !== "object") return false;
    const isMap = (m) => m && typeof m === "object" && !Array.isArray(m) && Object.values(m).every(Number.isFinite);
    state.savedCase = typeof saved.case === "string" ? saved.case : null;
    if (MAJORS.includes(saved.major)) getEl("major").value = saved.major;
    for (const k of ["min", "max", "terms"]) if (/^\d{1,3}$/.test(String(saved[k] ?? ""))) getEl(k).value = saved[k];
    if (isMap(saved.pins)) state.pins = saved.pins;
    if (Array.isArray(saved.excluded)) state.excluded = new Set(saved.excluded.filter((x) => typeof x === "string"));
    if (isMap(saved.completed)) state.completed = saved.completed;
    if (isMap(saved.failed)) state.failed = saved.failed;
    if (saved.extra && typeof saved.extra === "object" && Object.values(saved.extra).every((v) => typeof v === "string")) state.extra = saved.extra;
    if (validCohort(saved.cohort)) getEl("cohort").value = String(saved.cohort);
    if (saved.view === "groups" || saved.view === "terms") state.view = saved.view;
    if (typeof saved.saved?.key === "string" && isMap(saved.saved.terms)) state.saved = saved.saved;
    return Boolean(state.savedCase || Object.keys(state.pins).length || state.excluded.size || hasPersonal());
}

// Lists may be repeated parameters separated by "," or ";", the same syntax the server accepts.
const readList = (query, ...keys) =>
    keys.flatMap((k) => query.getAll(k)).join(",").split(/[,;]/).map((x) => x.trim()).filter(Boolean);

// ["A:1", "B=2"] -> { A: 1, B: 2 }
function toMap(list) {
    const map = {};
    for (const part of list) {
        const [id, term] = part.split(/[:=]/).map((x) => x.trim());
        if (id) map[id] = Number(term) || 1;
    }
    return map;
}

// A plan handed over in the address (theme switch, shared link) replaces what this page remembered.
function adoptUrl() {
    const query = new URLSearchParams(window.location.search);
    if (![...query.keys()].length) return false;
    adoptQuery(query);
    history.replaceState(null, "", window.location.pathname + window.location.hash);
    return true;
}

function adoptQuery(query) {
    const take = (...keys) => {
        const v = keys.map((k) => query.get(k)).find((x) => x != null);
        keys.forEach((k) => query.delete(k));
        return v;
    };
    const completed = toMap(readList(query, "completed", "passed"));
    const failed = toMap(readList(query, "failed"));
    const included = readList(query, "include", "included");
    const timed = (x) => /[:=]/.test(x); // "include=A:5" is a pin; a bare "include=A" lets the solver pick the term
    const pins = toMap([...readList(query, "pin"), ...included.filter(timed)]);
    const excluded = readList(query, "exclude", "excluded", "exclude_term", "term_exclude");
    for (const k of ["completed", "passed", "failed", "pin", "include", "included", "exclude", "excluded", "exclude_term", "term_exclude"]) query.delete(k);
    const untimed = included.filter((x) => !timed(x));
    if (untimed.length) query.set("include", untimed.join(","));
    const personal = Object.keys(completed).length || Object.keys(failed).length;
    const caseId = take("case") || "2";
    state.savedCase = personal ? "imported" : caseId;
    state.completed = personal || caseId === "imported" ? completed : null;
    state.failed = Object.keys(failed).length ? failed : null;
    state.pins = pins;
    state.excluded = new Set(excluded);
    const cohort = take("cohort");
    getEl("cohort").value = validCohort(cohort) ? cohort : String(defaultCohort(caseId));
    take("program"); // only one curriculum is supported
    const major = take("major", "cn");
    getEl("major").value = MAJORS.includes(major) ? major : "cntt";
    for (const k of ["min", "max", "terms"]) getEl(k).value = take(k) ?? "";
    state.extra = Object.fromEntries(query); // solver settings this page has no control for
}

// The portal bookmarklet opens this page with the score rows after "#imported=".
function takeHashRows() {
    const hash = window.location.hash;
    if (!hash.startsWith("#imported=")) return null;
    try {
        const rows = JSON.parse(decodeURIComponent(hash.slice("#imported=".length)));
        return Array.isArray(rows) ? rows : [];
    } catch {
        return [];
    }
}

function dropInclude(id) {
    if (!state.extra.include) return;
    const rest = state.extra.include.split(",").filter((x) => x !== id).join(",");
    const {include, ...others} = state.extra;
    state.extra = rest ? {...others, include: rest} : others;
}

const hasPersonal = () => Boolean(state.completed || state.failed);

function resetPersonal() {
    state.completed = null;
    state.failed = null;
}

const validCohort = value => COHORT_OPTIONS.some(option => option.value === String(value));

async function boot() {
    const rows = takeHashRows();
    getEl("cohort").replaceChildren(...COHORT_OPTIONS.map(({value, label}) => el("option", {value, textContent: label})));
    getEl("cohort").value = "";
    const restored = restore();
    const savedCohort = getEl("cohort").value;
    if (!savedCohort) getEl("cohort").value = String(defaultCohort(state.savedCase));
    if (rows) {
        const imported = await confirmPortal(rows, savedCohort);
        history.replaceState(null, "", window.location.pathname + (imported ? "" : window.location.search));
        if (!imported) {
            adoptUrl();
            await load(undefined, undefined, false);
        }
        return;
    }
    const fromUrl = adoptUrl();
    await load();
    if (restored && !fromUrl && !hasPersonal() && state.data && !isOk(state.data)) {
        // The remembered choices no longer give a valid plan: start clean instead of getting stuck.
        state.pins = {};
        state.excluded.clear();
        state.extra = {};
        resetPersonal();
        state.savedCase = null;
        getEl("case").value = "2";
        clearSaved();
        await load();
        show("warn", t("restore_failed"));
    }
}

function params() {
    const p = new URLSearchParams(state.extra);
    // Personal history must never be mixed with a sample student's.
    p.set("case", hasPersonal() ? "imported" : getEl("case").value || state.savedCase || "2");
    p.set("program", PROGRAM);
    p.set("major", getEl("major").value);
    for (const key of ["min", "max", "terms"]) if (getEl(key).value) p.set(key, getEl(key).value);
    for (const key of ["completed", "failed"]) {
        const list = Object.entries(state[key] || {}).map(([id, t]) => `${id}:${t}`).join(",");
        if (list) p.set(key, list);
    }
    p.set("cohort", getEl("cohort").value);
    const pins = Object.entries(state.pins).map(([id, t]) => `${id}:${t}`).join(",");
    if (pins) p.set("pin", pins);
    if (state.excluded.size) p.set("exclude", [...state.excluded].join(","));
    return p;
}

function show(kind, ...lines) {
    const box = getEl("message");
    box.hidden = !lines.length;
    box.className = kind;
    box.replaceChildren(...lines.map((l) => el("div", {textContent: l})));
}

// Run a user edit (pin, exclude...) and keep the previous plan if the new one cannot be built.
function change(edit, at) {
    const before = {pins: {...state.pins}, excluded: new Set(state.excluded), extra: {...state.extra}, at};
    state.error = null;
    edit();
    return load(before, "toast_updated");
}

function handleLoadError(error, rollback) {
    toast(t("toast_failed"), "error");
    if (rollback && state.data) return fail(rollback, [t("cant_build", {e: error.message})]);
    show("error", t("cant_build", {e: error.message}));
}

async function load(rollback = null, toastKey = null, save = true, timingTrigger = null, timingUserInitiated = false) {
    if (state.busy) return;
    state.busy = true;
    showLoading();
    const timingStart = timingTrigger ? performance.now() : 0;
    let query = "";
    try {
        query = String(params());
        const res = await fetch(`/api/run?${query}`);
        const data = await res.json();
        if (timingTrigger) {
            const clientElapsedMs = Number((performance.now() - timingStart).toFixed(2));
            const serverCacheHit = Boolean(data?.cache_hit);
            reportParamTiming({
                source: "frontend-simple",
                userInitiated: timingUserInitiated,
                trigger: timingTrigger,
                case: hasPersonal() ? "imported" : getEl("case").value || state.savedCase || "2",
                major: getEl("major").value,
                cohort: optionalNumber("cohort") || null,
                params: timingParams(),
                status: res.ok ? (data?.status ?? "UNKNOWN") : "ERROR",
                client_elapsed_ms: clientElapsedMs,
                solver_elapsed_ms: typeof data?.elapsed_ms === "number" ? data.elapsed_ms : null,
                client_cache_hit: false,
                server_cache_hit: serverCacheHit,
                cache_hit: serverCacheHit,
                query,
                error: res.ok ? null : (data?.error || `HTTP ${res.status}`),
            });
        }
        if (!res.ok) {
            handleLoadError(new Error(data.error || t("http_err", {n: res.status})), rollback);
            return;
        }
        if (!["OPTIMAL", "FEASIBLE"].includes(data.status) && rollback && state.data) {
            const d = data.diagnostics;
            toast(t("toast_not_applied"), "error");
            return fail(rollback, [t("not_applied"), ...[d?.headline, ...(d?.items || [])].filter(Boolean)]);
        }
        if (state.saved && !new URLSearchParams(state.saved.key).has("cohort")) {
            const legacy = new URLSearchParams(query);
            legacy.delete("cohort");
            if (legacy.toString() === state.saved.key && Number(getEl("cohort").value) === defaultCohort(state.savedCase)) state.saved.key = query;
        }
        const kept = state.saved?.key === query;
        state.data = {
            ...(kept ? applySavedScheduleOverlay(data, savedPlan()).data : data),
            query,
            stale: kept && state.saved.stale
        };
        fillCases(data);
        render();
        if (save && isOk(data)) persist();
        if (toastKey) {
            const ok = ["OPTIMAL", "FEASIBLE"].includes(data.status);
            toast(t(ok ? toastKey : "toast_failed"), ok ? "ok" : "error");
        }
    } catch (e) {
        if (timingTrigger) {
            const clientElapsedMs = Number((performance.now() - timingStart).toFixed(2));
            reportParamTiming({
                source: "frontend-simple",
                userInitiated: timingUserInitiated,
                trigger: timingTrigger,
                case: hasPersonal() ? "imported" : getEl("case").value || state.savedCase || "2",
                major: getEl("major").value,
                cohort: optionalNumber("cohort") || null,
                params: timingParams(),
                status: "ERROR",
                client_elapsed_ms: clientElapsedMs,
                solver_elapsed_ms: null,
                client_cache_hit: false,
                server_cache_hit: false,
                cache_hit: false,
                query,
                error: e.message,
            });
        }
        handleLoadError(e, rollback);
    } finally {
        state.busy = false;
        hideLoading();
    }
}

// Put the error where the user was working (the course row or the term), not at the top of the page.
function fail(rollback, lines) {
    state.pins = rollback.pins;
    state.excluded = rollback.excluded;
    state.extra = rollback.extra;
    state.error = {at: rollback.at, lines};
    render();
    document.querySelector(".inline-error")?.scrollIntoView({block: "nearest"});
}

function errorBox() {
    const close = el("button", {type: "button", className: "icon always", title: t("close"), textContent: "✕"});
    close.addEventListener("click", () => {
        state.error = null;
        render();
    });
    return el("div", {className: "inline-error", role: "alert"},
        el("div", {}, ...state.error.lines.map((l) => el("div", {textContent: l}))), close);
}

const errorAt = (key, value) => state.error?.at?.[key] === value;

let toastTimer;

function toast(message, kind = "ok") {
    const box = getEl("toast");
    box.textContent = message;
    box.className = kind;
    box.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
        box.hidden = true;
    }, kind === "ok" ? 3000 : 6000);
}

function fillCases(data) {
    const options = data.cases.map((c) => el("option", {value: c.id, textContent: c.name}));
    if (hasPersonal()) options.push(el("option", {value: "imported", textContent: t("case_imported")}));
    getEl("case").replaceChildren(...options);
    getEl("case").value = hasPersonal() ? "imported" : data.case_id;
}

// A hard case can keep the solver busy for a while: say so, so the page never looks frozen.
let loadingDelay, loadingTick;

function showLoading() {
    const started = Date.now();
    const draw = () => {
        const seconds = Math.floor((Date.now() - started) / 1000);
        getEl("loadingText").textContent = t("loading");
        getEl("loadingSub").textContent = t(seconds >= 6 ? "loading_slow" : "loading_time", {s: seconds});
    };
    loadingDelay = setTimeout(() => { // a quick answer should not flash the screen
        draw();
        getEl("loading").hidden = false;
        loadingTick = setInterval(draw, 1000);
    }, 300);
}

function hideLoading() {
    clearTimeout(loadingDelay);
    clearInterval(loadingTick);
    getEl("loading").hidden = true;
}

function render() {
    /** @type {PlannerData} */
    const data = state.data;
    getEl("sampleNote").hidden = new URLSearchParams(data.query).get("case") === "imported";
    const d = data.diagnostics;
    const stale = data.stale;
    const hasCycleWarning = (data.warnings || []).some((w) => w?.code === "prerequisite_cycle");
    if (stale) {
        show("warn", t("plan_stale"), ...(typeof stale === "string" ? [t("plan_stale_list", {list: stale})] : []));
    } else if (d) {
        const lines = [d.headline, ...(d.items || []), ...(d.suggestions || [])].filter(Boolean);
        show(data.status === "OPTIMAL" || data.status === "FEASIBLE" ? "warn" : "error", ...lines);
    } else if (hasCycleWarning) {
        // Only surface prerequisite cycles; group_mandatory_due_to_no_offering is expected with current offerings data.
        show("warn", t("cycle"));
    } else {
        show("ok");
        getEl("message").hidden = true;
    }

    const courses = data.courses.filter((c) => c.term != null);
    const passed = courses.filter((c) => c.passed);
    const planned = courses.filter((c) => !c.passed);
    const sum = (list) => list.reduce((s, c) => s + c.credits, 0);
    const lastTerm = Math.max(0, ...planned.map((c) => c.term));
    const firstPlan = planned.length ? Math.min(...planned.map((c) => c.term)) : 0;
    getEl("summary").textContent = planned.length
        ? t("summary", {c: sum(planned), n: lastTerm - firstPlan + 1, a: firstPlan, b: lastTerm, p: sum(passed)})
        : t("summary_done", {p: sum(passed)});
    // A failed elective may be replaced by another course: count the two outcomes apart.
    const failedOpen = isOk(data) ? data.courses.filter((c) => c.failed && !c.passed) : [];
    const retakes = failedOpen.filter((c) => c.term != null).length;
    const replaced = failedOpen.filter((c) => c.term == null && !state.excluded.has(c.id));
    if (retakes) getEl("summary").textContent += " " + t("retakes", {n: retakes});
    if (replaced.length) getEl("summary").textContent += " " + t("not_retaken", {n: replaced.length});

    const root = getEl("plan");
    root.replaceChildren();
    if (state.view === "groups") {
        root.append(...groupBlocks(data.courses));
    } else {
        if (passed.length) root.append(passedBlock(passed, sum(passed)));
        const terms = [...new Set(planned.map((c) => c.term))].sort((a, b) => a - b);
        for (const t of terms) root.append(termBlock(t, planned.filter((c) => c.term === t)));
        if (replaced.length) root.append(replacedBlock(replaced));
    }
    for (const b of document.querySelectorAll(".tabs button")) b.setAttribute("aria-selected", String(b.dataset.view === state.view));
    renderRemoved();
}

function groupBlocks(all) {
    const known = new Set(GROUPS);
    const order = [...GROUPS, ...[...new Set(all.map((c) => c.group_id))].filter((id) => !known.has(id))];
    const blocks = [];
    for (const id of order) {
        const list = all.filter((c) => c.group_id === id).sort((a, b) => a.id.localeCompare(b.id));
        if (!list.length) continue;
        const taken = list.filter((c) => c.term != null).length;
        const rows = list.flatMap((c) => courseRows(c, {mode: "groups"}));
        const box = el("details", {className: "term"},
            el("summary", {}, el("span", {textContent: groupName(id)}), el("span", {
                className: "sum",
                textContent: t("in_plan", {a: taken, b: list.length})
            })),
            el("table", {}, el("tbody", {}, ...rows)));
        box.open = state.openGroups.has(id);
        box.addEventListener("toggle", () => (box.open ? state.openGroups.add(id) : state.openGroups.delete(id)));
        blocks.push(box);
    }
    return blocks;
}

function passedBlock(list, credits) {
    const rows = [...list].sort((a, b) => a.term - b.term || a.id.localeCompare(b.id));
    const body = [];
    for (const c of rows) body.push(...courseRows(c, {note: t("term", {t: c.term})}));
    return el("details", {className: "term"},
        el("summary", {}, el("span", {textContent: t("done_block", {n: list.length})}), el("span", {
            className: "sum",
            textContent: t("credits", {n: credits})
        })),
        el("table", {}, el("tbody", {}, ...body)));
}

// Failed courses the plan does not repeat would otherwise be invisible in the term view.
function replacedBlock(list) {
    const rows = list.flatMap((c) => courseRows(c, {mode: "groups"}));
    const box = el("details", {className: "term replaced"},
        el("summary", {}, el("span", {textContent: t("replaced_block", {n: list.length})})),
        el("table", {}, el("tbody", {}, ...rows)));
    box.open = true;
    return box;
}

function termBlock(term, list) {
    const rows = [];
    for (const c of [...list].sort((a, b) => a.id.localeCompare(b.id))) rows.push(...courseRows(c));
    const box = el("section", {className: "term"},
        el("h2", {}, el("span", {textContent: t("term", {t: term})}), el("span", {
            className: "sum",
            textContent: t("credits", {n: list.reduce((s, c) => s + c.credits, 0)})
        })),
        el("table", {}, el("tbody", {}, ...rows)));
    const add = el("button", {type: "button", className: "btn", textContent: t("add_btn")});
    add.addEventListener("click", () => openAddDialog(term));
    box.append(el("div", {className: "add"}, add));
    if (errorAt("term", term)) box.append(errorBox());
    return box;
}

function courseRows(c, {note, mode = "terms"} = {}) {
    const open = state.open.has(c.id);
    const gone = state.excluded.has(c.id);
    const pinned = c.id in state.pins;
    const actions = el("td", {className: "act"});
    const btn = (text, title, cls, fn) => {
        const b = el("button", {type: "button", className: "icon " + cls, title, textContent: text});
        b.addEventListener("click", fn);
        actions.append(b);
        return b;
    };
    const info = btn("i", t("why"), open ? "open" : "", () => {
        open ? state.open.delete(c.id) : state.open.add(c.id);
        render();
    });
    info.setAttribute("aria-expanded", open);
    const validTerms = c.passed || gone ? [] : getValidPinTerms(c.id, state.data);
    if (!c.passed && !gone) {
        if (pinned) btn("📌", t("pinned_tip", {t: state.pins[c.id]}), "on", () => change(() => {
            delete state.pins[c.id];
        }, {id: c.id}));
        else if (mode === "groups" && validTerms.length) btn("📌", t("pin_tip"), "", () => {
            state.picking = c.id;
            render();
        });
        if (c.term != null) btn("✕", t("remove_tip"), "", () => change(() => {
            state.excluded.add(c.id);
            delete state.pins[c.id];
            dropInclude(c.id);
        }, {id: c.id}));
    }

    let where = note || "";
    if (mode === "groups") {
        where = c.passed ? t("passed_in", {t: c.term}) : gone ? t("gone") : c.term != null ? t("term", {t: c.term}) : validTerms.length ? "" : t("no_offer");
    }
    const whereCell = el("td", {className: "where"});
    if (mode === "groups" && state.picking === c.id) {
        const pick = el("select", {"aria-label": t("pick_label")},
            el("option", {value: "", textContent: t("pick_term")}),
            ...validTerms.map((n) => el("option", {value: n, textContent: t("term", {t: n})})));
        pick.addEventListener("change", () => {
            if (pick.value) {
                state.picking = null;
                void change(() => {
                    state.pins[c.id] = Number(pick.value);
                }, {id: c.id});
            }
        });
        pick.addEventListener("blur", () => {
            if (state.picking === c.id) {
                state.picking = null;
                render();
            }
        });
        whereCell.append(pick);
        queueMicrotask(() => pick.focus());
    } else {
        whereCell.textContent = pinned && mode === "groups" ? t("pinned_in", {t: state.pins[c.id]}) : where;
    }

    const rows = [el("tr", {className: c.passed || gone ? "passed" : ""},
        el("td", {className: "id", textContent: c.display_id || c.id}),
        el("td", {}, c.name + (mode === "terms" && note ? ` (${note})` : ""),
            c.failed && !c.passed ? el("span", {
                className: "retake",
                textContent: ` (${t(c.term != null ? "retake" : "failed_mark")})`
            }) : null),
        el("td", {className: "cr", textContent: t("cr", {n: c.credits})}),
        mode === "groups" ? whereCell : null,
        actions)];
    if (open) {
        // The server words every failed course as "must be retaken", which is wrong when the plan skips it.
        const lines = (c.reasons || []).map((r) => (r.code === "retake_failed" && c.term == null ? t("r_failed_skipped", r) : reasonText(r)));
        if (pinned) lines.unshift(t("you_pinned", {t: state.pins[c.id]}));
        rows.push(el("tr", {className: "why"}, el("td", {colSpan: 5}, el("ul", {}, ...lines.map((l) => el("li", {textContent: l}))))));
    }
    if (errorAt("id", c.id) && mode !== "removed") rows.push(el("tr", {}, el("td", {
        colSpan: 5,
        className: "errcell"
    }, errorBox())));
    return rows;
}

function renderRemoved() {
    const box = getEl("removed");
    box.hidden = !state.excluded.size;
    if (box.hidden) return;
    const names = new Map(state.data.courses.map((c) => [c.id, `${c.display_id || c.id} ${c.name}`]));
    box.querySelector("summary").textContent = t("removed", {n: state.excluded.size});
    box.querySelector("ul").replaceChildren(...[...state.excluded].map((id) => {
        const undo = el("button", {type: "button", textContent: t("undo")});
        undo.addEventListener("click", () => change(() => {
            state.excluded.delete(id);
        }, {id}));
        return el("li", {}, `${names.get(id) ?? id}`, undo, errorAt("id", id) ? errorBox() : null);
    }));
}

// Controls
for (const b of document.querySelectorAll(".tabs button")) b.addEventListener("click", () => {
    state.view = b.dataset.view;
    state.picking = null;
    state.error = null;
    if (state.data) {
        render();
        persist();
    }
});

function fillMajors() {
    const keep = getEl("major").value;
    getEl("major").replaceChildren(...MAJORS.map((v) => el("option", {value: v, textContent: t("m_" + v)})));
    if (keep) getEl("major").value = keep;
}

function applyLanguage() {
    translatePage();
    fillMajors();
    if (getEl("addDialog").open) getEl("addDialog").close();
    if (state.data) {
        fillCases(state.data);
        render();
    }
}

// Settings gear: this page is the "simple" theme; the others live on the main page.
initSettings({
    themes: THEMES,
    getTheme: () => "simple",
    onTheme: (name) => {
        saveTheme(name);
        if (name !== "simple") window.location.assign(`${MAIN_URL}?${params()}`); // keep the plan
    },
    onLanguage: applyLanguage, // also draws the page's text the first time
});
getEl("form").addEventListener("submit", (e) => {
    e.preventDefault();
    state.saved = null;
    state.pins = {};
    state.excluded.clear();
    void load(undefined, "toast_built", true, "simple:form", e.isTrusted);
});
getEl("case").addEventListener("change", () => {
    if (getEl("case").value !== "imported") {
        resetPersonal();
        getEl("cohort").value = String(defaultCohort(getEl("case").value));
    }
});
const importDialog = getEl("importDialog");
const bookmarklet = buildBookmarkletHref(window.location.origin, "/simple/index.html");
getEl("bookmarklet").href = bookmarklet;
getEl("bookmarklet").addEventListener("click", (e) => {
    e.preventDefault();
    getEl("importHint").textContent = t("bm_drag");
});
getEl("copyBookmarklet").addEventListener("click", async () => {
    try {
        await navigator.clipboard.writeText(bookmarklet);
        getEl("importHint").textContent = t("bm_copied");
    } catch {
        getEl("importHint").textContent = t("bm_copy_failed");
    }
});
getEl("importBtn").addEventListener("click", () => {
    getEl("importHint").textContent = "";
    getEl("clearImport").hidden = !hasPersonal();
    importDialog.showModal();
});
getEl("importClose").addEventListener("click", () => importDialog.close());
importDialog.addEventListener("click", (e) => {
    if (e.target === importDialog) importDialog.close();
});
getEl("chooseFile").addEventListener("click", () => getEl("importFile").click());
getEl("clearImport").addEventListener("click", () => {
    importDialog.close();
    resetPersonal();
    state.pins = {};
    state.excluded.clear();
    state.savedCase = "2";
    getEl("case").value = "2";
    void load(undefined, "toast_built");
});

function matchHistory(r, courses) {
    const aliasToId = new Map();
    for (const c of courses) {
        aliasToId.set(c.id, c.id);
        if (c.display_id) aliasToId.set(c.display_id, c.id);
        for (const a of c.aliases || []) aliasToId.set(a, c.id);
    }
    const remap = (map) => {
        const out = {};
        for (const [id, term] of Object.entries(map || {})) {
            const canon = aliasToId.get(id);
            if (!canon) continue;
            if (!(canon in out) || Number(term) > Number(out[canon])) out[canon] = term;
        }
        return out;
    };
    return {completed: remap(r.completedMap), failed: remap(r.failedMap)};
}

async function applyImport(r, source) {
    const {completed, failed} = matchHistory(r, state.data?.courses || []);
    const passedCount = Object.keys(completed).length, failedCount = Object.keys(failed).length;
    if (!passedCount && !failedCount) return show("error", t("no_match_file"));
    state.completed = completed;
    state.failed = failedCount ? failed : null;
    if (validCohort(r.cohort)) getEl("cohort").value = String(r.cohort);
    state.pins = {};
    state.excluded.clear();
    await load(undefined, "toast_built");
    if (isOk(state.data)) show("ok", t("imported", {n: passedCount, k: failedCount, f: source})); // else keep the solver's explanation visible
}

const savedPlan = () => ({scheduleMap: new Map(Object.entries(state.saved.terms))});

const historyKey = (map) => JSON.stringify(Object.entries(map || {}).map(([id, term]) => [id, Number(term)]).sort());

async function fetchRun(query) {
    const res = await fetch(`/api/run?${query}`);
    return res.ok ? res.json() : null;
}

function confirmPortal(rows, savedCohort) {
    const dialog = getEl("portalDialog");
    const cohort = getEl("portalCohort");
    const major = getEl("portalMajor");
    const button = getEl("portalConfirm");
    const status = getEl("portalStatus");
    const query = new URLSearchParams(location.search);
    cohort.replaceChildren(...Array.from(getEl("cohort").options, option => option.cloneNode(true)));
    major.replaceChildren(...Array.from(getEl("major").options, option => option.cloneNode(true)));
    cohort.value = [
        query.get("cohort"),
        state.savedCase === "imported" ? savedCohort : null,
        earliestPortalYear(rows),
        savedCohort,
        defaultCohort(query.get("case") || state.savedCase),
    ].find(validCohort);
    const requestedMajor = query.get("major") || query.get("cn");
    major.value = MAJORS.includes(requestedMajor) ? requestedMajor : getEl("major").value;
    button.disabled = !rows.length;
    status.textContent = rows.length ? "" : t("portal_invalid");
    getEl("portalClose").onclick = () => dialog.close();
    getEl("portalForm").onsubmit = async event => {
        event.preventDefault();
        if (button.disabled) return;
        button.disabled = cohort.disabled = major.disabled = true;
        status.textContent = t("portal_loading");
        try {
            const request = params();
            for (const key of ["completed", "failed", "pin", "exclude", "include"]) request.delete(key);
            request.set("case", "imported");
            request.set("cohort", cohort.value);
            request.set("major", major.value);
            const catalog = await fetchRun(request);
            if (!dialog.open) return;
            if (!catalog?.courses?.length) {
                status.textContent = t("portal_retry");
                return;
            }
            const history = matchHistory(parseStudiedData(rows, catalog.courses), catalog.courses);
            if (!Object.keys(history.completed).length && !Object.keys(history.failed).length) {
                status.textContent = t("portal_no_match");
                return;
            }
            for (const [key, courses] of Object.entries(history)) {
                const list = Object.entries(courses).map(([id, term]) => `${id}:${term}`).join(",");
                if (list) request.set(key, list);
            }
            const data = await fetchRun(request);
            if (!dialog.open) return;
            if (!data?.courses?.length) {
                status.textContent = t("portal_retry");
                return;
            }
            adoptQuery(new URLSearchParams(request));
            state.saved = null;
            state.error = null;
            state.data = {...data, query: String(request)};
            fillCases(data);
            render();
            persist();
            dialog.close("imported");
        } catch (error) {
            status.textContent = error.message;
        } finally {
            button.disabled = cohort.disabled = major.disabled = false;
        }
    };
    const closed = new Promise(resolve => dialog.addEventListener("close", () => resolve(dialog.returnValue === "imported"), {once: true}));
    dialog.showModal();
    return closed;
}

async function withoutSampleHistory(saved) {
    if (!saved.case || saved.case === "imported") return saved;
    const query = new URLSearchParams({case: saved.case, program: PROGRAM});
    for (const k of ["major", "cohort"]) if (saved[k] != null) query.set(k, saved[k]);
    const sample = await fetchRun(query).catch(() => null);
    if (!sample) return saved;
    const pick = (flag, term) => Object.fromEntries(sample.courses.filter((c) => c[flag]).map((c) => [c.id, c[term] || 1]));
    const same = historyKey(pick("passed", "term")) === historyKey(saved.completed)
        && historyKey(pick("failed", "failed_term")) === historyKey(saved.failed);
    if (!same) return saved;
    const {completed, failed, ...rest} = saved;
    return rest;
}

async function openPlan(plan, name) {
    const saved = await withoutSampleHistory(plan.params);
    const before = {...state};
    const inputs = ["major", "cohort", "min", "max", "terms"].map((k) => [k, getEl(k).value]);
    adoptQuery(new URLSearchParams(buildSearchFromPlanParams(saved)));
    getEl("case").replaceChildren();
    state.error = null;
    state.saved = plan.scheduleMap ? {
        key: String(params()),
        terms: Object.fromEntries(plan.scheduleMap),
        stale: true
    } : null;
    await load();
    if (state.data === before.data || !isOk(state.data)) {
        Object.assign(state, before);
        for (const [k, v] of inputs) getEl(k).value = v;
        if (state.data) {
            fillCases(state.data);
            render();
        }
        return show("error", t("open_failed"));
    }
    const known = new Set(state.data.courses.map((c) => c.id));
    /** @type {Course[]} */
    const courses = state.data.courses;
    const changed = [...(plan.scheduleMap?.keys() ?? [])].filter((id) => !known.has(id))
        .concat(courses.filter((c) => !c.passed && c.term != null && c.offered_terms && c.offered_terms.indexOf(c.term) === -1).map((c) => c.id));
    if (state.saved) {
        const candidate = state.data;
        showLoading();
        let valid;
        try {
            valid = !changed.length && await meetsCurrentRules(candidate, candidate.query, state.pins);
        } finally {
            hideLoading();
        }
        if (candidate !== state.data || !state.saved) return;
        state.saved.stale = valid ? false : changed.join(", ") || true;
        state.data.stale = state.saved.stale;
        persist();
        render();
        if (!valid) return;
    }
    show("ok", t("plan_opened", {f: name}));
}

function asSavedPlan(text) {
    try {
        return parseExportedPlan(JSON.parse(text.replace(/^\uFEFF/, "")));
    } catch {
        return null;
    }
}

getEl("saveBtn").addEventListener("click", () => {
    if (!isOk(state.data)) return toast(t("no_plan"), "error");
    if (state.data.stale) return toast(t("save_stale"), "error");
    toast(t("saved_file", {f: savePlanFile(state.data, `?${state.data.query}`)}));
});
getEl("openBtn").addEventListener("click", () => getEl("importFile").click());
getEl("printBtn").addEventListener("click", () => window.print());
initPrintView(() => state.data);

getEl("importFile").addEventListener("change", async (e) => {
    const file = e.target.files[0];
    e.target.value = "";
    if (!file) return;
    try {
        importDialog.close();
        const text = await file.text();
        const plan = asSavedPlan(text);
        if (plan) await openPlan(plan, file.name);
        else await applyImport(parseStudiedData(text, state.data?.courses || [], {fileName: file.name}), file.name);
    } catch (err) {
        show("error", t("read_err", {e: err.message}));
    }
});


// Add-course dialog: only courses that can actually be taken in the chosen term.
const dialog = getEl("addDialog");

function openAddDialog(term) {
    const max = state.data.limits.max_credits;
    const used = state.data.courses.filter((c) => c.term === term).reduce((n, c) => n + c.credits, 0);
    const room = max - used;
    const all = getEligibleCoursesForTerm(term, state.data).filter((c) => !state.excluded.has(c.id) && c.credits <= room);
    const groupIds = [...new Set(all.map((c) => c.group_id))];
    getEl("addTitle").textContent = t("add_title", {t: term});
    const search = getEl("addSearch"), filter = getEl("addGroup"), list = getEl("addList");
    search.value = "";
    filter.replaceChildren(el("option", {value: "", textContent: t("all_groups")}),
        ...groupIds.map((id) => el("option", {value: id, textContent: groupName(id)})));
    const draw = () => {
        const q = search.value.trim().toLowerCase();
        const rows = all.filter((c) => (!filter.value || c.group_id === filter.value)
            && (!q || [c.id, c.display_id, ...(c.aliases || [])].filter(Boolean).some((code) => code.toLowerCase().includes(q)) || c.name.toLowerCase().includes(q)));
        getEl("addCount").textContent = t("add_count", {n: rows.length, t: term, u: used, m: max});
        list.replaceChildren(...rows.map((c) => {
            const btn = el("button", {type: "button", className: "btn", textContent: t("add")});
            btn.addEventListener("click", () => {
                dialog.close();
                void change(() => {
                    state.pins[c.id] = term;
                }, {term});
            });
            return el("tr", {},
                el("td", {className: "id", textContent: c.display_id || c.id}),
                el("td", {}, c.name, el("div", {className: "sub", textContent: groupName(c.group_id)})),
                el("td", {className: "cr", textContent: t("cr", {n: c.credits})}),
                el("td", {className: "where", textContent: c.term != null ? t("now_in", {t: c.term}) : ""}),
                el("td", {className: "act"}, btn));
        }));
        if (!rows.length) list.append(el("tr", {}, el("td", {colSpan: 5, textContent: t("no_match")})));
    };
    search.oninput = draw;
    filter.onchange = draw;
    draw();
    dialog.showModal();
    search.focus();
}

getEl("addClose").addEventListener("click", () => dialog.close());
dialog.addEventListener("click", (e) => {
    if (e.target === dialog) dialog.close();
});

boot().catch((error) => {
    show("error", t("cant_build", {e: error.message}));
});
