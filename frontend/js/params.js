// Solver parameter panel. The markup (selects, preset rows, sliders) and the open/closed state live
// in index.html and CSS; this file only reads the page's controls, keeps them in step with the URL
// and the solver's answer, and asks for a re-solve when one changes.
//   select[data-setting]   case / cohort / major (the panel and the Menu dialog share these)
//   tr[data-preset]        preset rows; their numbers are data-* attributes
//   input[data-key]        sliders; the value label is the next element

const PARAM_KEYS = ["min", "max", "c_ideal", "m1", "m2", "w1", "w2"];
const SLIDER_KEYS = ["terms", ...PARAM_KEYS];

const CASE_OPTIONS = [
    {value: "1", label: "Test Case 1 (Hoàn thành Năm 1: 10 môn - 39 TC)", cohort: 2025},
    {value: "2", label: "Test Case 2 (Hoàn thành 4 Kỳ: 16 môn - 58 TC)", cohort: 2025},
    {value: "3", label: "Test Case 3 (Sinh viên mới: 0 môn)", cohort: 2026},
    {value: "4", label: "Test Case 4 (Rớt CSC10012 Kỳ 1 & CSC10004 Kỳ 2)", cohort: 2025},
    {value: "5", label: "Test Case 5 (Rớt hết 4 môn Kỳ 1: 0 TC đạt)", cohort: 2026},
];

export const COHORT_OPTIONS = [
    {value: "2023", label: "K2023"},
    {value: "2024", label: "K2024"},
    {value: "2025", label: "K2025"},
    {value: "2026", label: "K2026"},
];

export function defaultCohort(caseId = "2") {
    return CASE_OPTIONS.find(option => option.value === caseId)?.cohort ?? 2025;
}

function normalizeMajor(raw) {
    const key = String(raw || "cntt").toLowerCase().trim();
    return key === "mmt_vt" ? "mmt" : key;
}

function readValuesFromUrlAndLimits(base, limits = {}) {
    const params = new URLSearchParams(window.location.search);
    const num = (key, fallback) => {
        const raw = params.get(key);
        if (raw !== null && raw !== "" && !Number.isNaN(Number(raw))) return Number(raw);
        return fallback;
    };
    const caseId = params.get("case") || String(limits.case ?? "2");
    const cohortRaw = params.get("cohort");
    const cohort = COHORT_OPTIONS.some(option => option.value === cohortRaw)
        ? cohortRaw
        : String(limits.cohort ?? defaultCohort(caseId));
    const major = normalizeMajor(params.get("major") || params.get("cn") || limits.major || "cntt");
    return {
        case: caseId,
        cohort,
        major,
        terms: num("terms", limits.terms ?? 12),
        min: num("min", limits.min_credits ?? base.min),
        max: num("max", limits.max_credits ?? base.max),
        c_ideal: num("c_ideal", limits.max_credits ?? base.c_ideal),
        m1: num("m1", base.m1),
        m2: num("m2", base.m2),
        w1: num("w1", base.w1),
        w2: num("w2", base.w2),
    };
}

export function initParamPanel(container, {onApply}) {
    if (!container) {
        return {
            sync: () => {
            }, getSelection: () => ({}), setSelection: () => {
            }
        };
    }

    const badge = container.querySelector(".param-badge");
    const selects = [...document.querySelectorAll("select[data-setting]")];
    const selectsFor = (key) => selects.filter((s) => s.dataset.setting === key);

    const presets = [...container.querySelectorAll("[data-preset]")].map((row) => ({
        id: row.dataset.preset,
        label: row.firstElementChild.textContent,
        row,
        ...Object.fromEntries(PARAM_KEYS.map((k) => [k, Number(row.dataset[k])])),
    }));
    const sliders = new Map(
        [...container.querySelectorAll("input[data-key]")].map((input) => [
            input.dataset.key,
            {input, valueEl: input.nextElementSibling},
        ]),
    );

    let values = readValuesFromUrlAndLimits(presets[0]);

    const matchingPresetId = () => presets.find((p) => PARAM_KEYS.every((k) => p[k] === Number(values[k])))?.id ?? "custom";

    const cohortOfCase = (id) => {
        const option = [...(selectsFor("case")[0]?.options ?? [])].find((o) => o.value === id);
        return option?.dataset.cohort;
    };

    const clearStudiedUrlParams = () => {
        const url = new URL(window.location.href);
        for (const key of ["completed", "passed", "failed"]) url.searchParams.delete(key);
        history.replaceState(null, "", url);
    };

    function syncCaseOptions(cases) {
        if (!Array.isArray(cases) || !cases.length) return;
        for (const select of selectsFor("case")) {
            select.replaceChildren(...cases.map((c) => {
                const option = new Option(c.name || `Test Case ${c.id}`, String(c.id));
                if (c.cohort != null) option.dataset.cohort = String(c.cohort);
                return option;
            }));
            if (new URLSearchParams(window.location.search).get("case") === "imported" &&
                !cases.some((c) => String(c.id) === "imported")) {
                select.add(new Option("Imported courses", "imported"));
            }
        }
    }

    function syncInputs() {
        for (const select of selects) select.value = values[select.dataset.setting];
        for (const [key, {input, valueEl}] of sliders) {
            const val = values[key];
            if (key === "terms" && Number.isFinite(val)) {
                const baseMin = Number(input.dataset.baseMin ?? (input.dataset.baseMin = input.min));
                const baseMax = Number(input.dataset.baseMax ?? (input.dataset.baseMax = input.max));
                input.min = String(Math.min(baseMin, val));
                input.max = String(Math.max(baseMax, val));
            }
            input.value = String(val);
            valueEl.textContent = String(val);
        }
        const activeId = matchingPresetId();
        badge.textContent = presets.find((p) => p.id === activeId)?.label ?? "Custom";
        for (const {id, row} of presets) row.classList.toggle("active", id === activeId);
    }

    function commit(trigger = "param:change", userInitiated = false) {
        const startedAt = performance.now();
        const url = new URL(window.location.href);
        url.searchParams.set("case", values.case);
        url.searchParams.set("cohort", values.cohort);
        url.searchParams.set("major", values.major);
        url.searchParams.delete("cn");
        for (const key of SLIDER_KEYS) url.searchParams.set(key, String(values[key]));
        history.replaceState(null, "", url);
        onApply({trigger, startedAt, params: {...values}, userInitiated});
    }

    function setSelection(partial = {}, userInitiated = false) {
        const keys = Object.keys(partial).filter((k) => partial[k] != null);
        const trigger = keys.length === 1 ? `select:${keys[0]}` : "select:multi";
        if (partial.case != null && partial.case !== values.case) {
            values.case = partial.case;
            const cohort = cohortOfCase(partial.case);
            if (cohort != null) values.cohort = String(cohort);
            clearStudiedUrlParams();
        }
        if (partial.cohort != null) values.cohort = String(partial.cohort);
        if (partial.major != null) values.major = partial.major;
        syncInputs();
        commit(trigger, userInitiated);
    }

    for (const select of selects) {
        select.addEventListener("change", (event) =>
            setSelection({[select.dataset.setting]: select.value}, event.isTrusted));
    }

    for (const preset of presets) {
        const activate = (event) => {
            values = {...values, ...Object.fromEntries(PARAM_KEYS.map((k) => [k, preset[k]]))};
            syncInputs();
            commit(`preset:${preset.id}`, event.isTrusted);
        };
        preset.row.addEventListener("click", activate);
        preset.row.addEventListener("keydown", (event) => {
            if (event.key === "Enter" || event.key === " ") {
                event.preventDefault();
                activate(event);
            }
        });
    }

    for (const [key, {input}] of sliders) {
        input.addEventListener("input", () => {
            values[key] = Number(input.value);
            if (key === "min" && values.min > values.max) values.max = values.min;
            else if (key === "max" && values.max < values.min) values.min = values.max;
            syncInputs();
        });
        input.addEventListener("change", (event) => commit(`slider:${key}`, event.isTrusted));
    }

    syncInputs();

    return {
        getSelection: () => ({case: values.case, cohort: values.cohort, major: values.major}),
        setSelection,
        sync(limits) {
            syncCaseOptions(limits?.cases);
            values = readValuesFromUrlAndLimits(presets[0], limits);
            syncInputs();
        },
    };
}
