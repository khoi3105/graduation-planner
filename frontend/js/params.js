import { el } from "./dom.js";

export const PARAM_PRESETS = [
  {
    id: "default",
    label: "Default",
    min: 10,
    max: 20,
    c_ideal: 20,
    m1: 10000,
    m2: 100,
    w1: 10,
    w2: 5,
  },
  {
    id: "balanced",
    label: "Balanced",
    min: 10,
    max: 18,
    c_ideal: 14,
    m1: 1,
    m2: 2000,
    w1: 10,
    w2: 5,
  },
  {
    id: "light",
    label: "Light Load",
    min: 10,
    max: 14,
    c_ideal: 10,
    m1: 0,
    m2: 2000,
    w1: 10,
    w2: 5,
  },
];

const SLIDER_DEFS = [
  { key: "min", label: "Min TC", min: 10, max: 18, step: 1 },
  { key: "max", label: "Max TC", min: 14, max: 22, step: 1 },
  { key: "c_ideal", label: "Ideal TC", min: 10, max: 22, step: 1 },
  { key: "m1", label: "Early (M1)", min: 0, max: 10000, step: 1 },
  { key: "m2", label: "Balance (M2)", min: 0, max: 3000, step: 50 },
  { key: "w1", label: "Depth (w1)", min: 0, max: 30, step: 1 },
  { key: "w2", label: "Rarity (w2)", min: 0, max: 20, step: 1 },
];

const PARAM_KEYS = ["min", "max", "c_ideal", "m1", "m2", "w1", "w2"];

const CASE_OPTIONS = [
  { value: "1", label: "Test Case 1 (Hoàn thành Năm 1: 10 môn - 39 TC)", cohort: 2025 },
  { value: "2", label: "Test Case 2 (Hoàn thành 4 Kỳ: 16 môn - 58 TC)", cohort: 2025 },
  { value: "3", label: "Test Case 3 (Sinh viên mới: 0 môn)", cohort: 2026 },
  { value: "4", label: "Test Case 4 (Rớt CSC10012 Kỳ 1 & CSC10004 Kỳ 2)", cohort: 2025 },
  { value: "5", label: "Test Case 5 (Rớt hết 4 môn Kỳ 1: 0 TC đạt)", cohort: 2026 },
];

export const COHORT_OPTIONS = [
  { value: "2023", label: "K2023" },
  { value: "2024", label: "K2024" },
  { value: "2025", label: "K2025" },
  { value: "2026", label: "K2026" },
];

const MAJOR_OPTIONS = [
  { value: "cntt", label: "CNTT (Công nghệ thông tin)" },
  { value: "ktpm", label: "KTPM (Kỹ thuật phần mềm)" },
  { value: "khmt", label: "KHMT (Khoa học máy tính)" },
  { value: "attt", label: "ATTT (An toàn thông tin)" },
  { value: "httt", label: "HTTT (Hệ thống thông tin)" },
  { value: "khdl", label: "KHDL (Khoa học dữ liệu)" },
  { value: "cngt", label: "CNGT (Công nghệ tri thức)" },
  { value: "mmt", label: "MMT & VT (Mạng máy tính)" },
  { value: "tgmt", label: "TGMT (Thị giác máy tính)" },
];

function normalizeMajor(raw) {
  const key = String(raw || "cntt").toLowerCase().trim();
  return key === "mmt_vt" ? "mmt" : key;
}

export function defaultCohort(caseId = "2") {
  return CASE_OPTIONS.find(option => option.value === caseId)?.cohort ?? 2025;
}

function readValuesFromUrlAndLimits(limits = {}) {
  const params = new URLSearchParams(window.location.search);
  const base = PARAM_PRESETS[0];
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
    min: num("min", limits.min_credits ?? base.min),
    max: num("max", limits.max_credits ?? base.max),
    c_ideal: num("c_ideal", limits.max_credits ?? base.c_ideal),
    m1: num("m1", base.m1),
    m2: num("m2", base.m2),
    w1: num("w1", base.w1),
    w2: num("w2", base.w2),
  };
}

function matchingPresetId(values) {
  const hit = PARAM_PRESETS.find((p) =>
    PARAM_KEYS.every((k) => String(p[k]) === String(values[k])),
  );
  return hit ? hit.id : "custom";
}

export function initParamPanel(container, { onApply }) {
  if (!container) {
    return {
      sync: () => {},
      getSelection: () => ({}),
      getSelectOptions: () => ({ cases: [], cohorts: [], majors: [] }),
      setSelection: () => {},
    };
  }

  let values = readValuesFromUrlAndLimits();
  let collapsed = true;

  const badge = el("span", { class: "param-badge", text: "Default" });
  const toggleBtn = el("button", {
    class: "param-toggle-btn",
    attrs: { type: "button", "aria-expanded": "false", title: "Toggle parameters panel" },
    text: "+",
  });
  const header = el("div", { class: "param-header" }, [
    el("div", { class: "param-title-wrap" }, [el("strong", { text: "Parameters" }), badge]),
    toggleBtn,
  ]);

  const rows = new Map();
  const tbody = el("tbody", {}, PARAM_PRESETS.map((preset) => {
    const activate = () => {
      values = { ...values, ...Object.fromEntries(PARAM_KEYS.map((k) => [k, preset[k]])) };
      syncInputs();
      commit();
    };
    const row = el("tr", {
      class: "param-preset-row",
      dataset: { preset: preset.id },
      attrs: { tabindex: "0", role: "button", "aria-label": `Apply ${preset.label} preset` },
    }, [
      el("td", { text: preset.label }),
      el("td", { text: `${preset.min}–${preset.max}` }),
      el("td", { text: String(preset.c_ideal) }),
      el("td", { text: `${preset.m1}/${preset.m2}` }),
    ]);
    row.addEventListener("click", activate);
    row.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        activate();
      }
    });
    rows.set(preset.id, row);
    return row;
  }));

  const table = el("table", { class: "param-table" }, [
    el("thead", {}, [
      el("tr", {}, [
        el("th", { text: "Preset" }),
        el("th", { text: "TC" }),
        el("th", { text: "Ideal" }),
        el("th", { text: "M1/M2" }),
      ]),
    ]),
    tbody,
  ]);

  const sliders = new Map();
  const sliderBox = el("div", { class: "param-sliders" }, SLIDER_DEFS.map((def) => {
    const valueEl = el("span", { class: "param-val", text: String(values[def.key]) });
    const input = el("input", {
      attrs: {
        type: "range",
        min: String(def.min),
        max: String(def.max),
        step: String(def.step),
        value: String(values[def.key]),
        "aria-label": def.label,
      },
    });
    input.addEventListener("input", () => {
      const next = Number(input.value);
      values[def.key] = next;
      if (def.key === "min" && values.min > values.max) {
        values.max = values.min;
      } else if (def.key === "max" && values.max < values.min) {
        values.min = values.max;
      }
      syncInputs();
    });
    input.addEventListener("change", () => commit());
    sliders.set(def.key, { input, valueEl });
    return el("label", { class: "param-slider-row" }, [
      el("span", { class: "param-slider-label", text: def.label }),
      input,
      valueEl,
    ]);
  }));

  const createSelect = (label, options, initial, onChange, { fullWidth = false } = {}) => {
    const select = el(
      "select",
      { class: "param-select", attrs: { "aria-label": label } },
      options.map((opt) =>
        el("option", { attrs: { value: opt.value }, text: opt.label }),
      ),
    );
    select.value = initial;
    select.addEventListener("change", () => onChange(select.value));
    return {
      select,
      row: el("label", {
        class: fullWidth ? "param-select-field param-select-field-full" : "param-select-field",
      }, [
        el("span", { class: "param-slider-label", text: label }),
        select,
      ]),
    };
  };

  const clearStudiedUrlParams = () => {
    const url = new URL(window.location.href);
    url.searchParams.delete("completed");
    url.searchParams.delete("passed");
    url.searchParams.delete("failed");
    history.replaceState(null, "", url);
  };

  let caseOptions = [...CASE_OPTIONS];
  const caseField = createSelect("Test Case", caseOptions, values.case, (val) => {
    values.case = val;
    const matched = caseOptions.find((c) => c.value === val);
    if (matched?.cohort != null) {
      values.cohort = String(matched.cohort);
    }
    clearStudiedUrlParams();
    syncInputs();
    commit();
  }, { fullWidth: true });

  const cohortField = createSelect("Cohort", COHORT_OPTIONS, values.cohort, (val) => {
    values.cohort = val;
    commit();
  });
  const majorField = createSelect("Specialization", MAJOR_OPTIONS, values.major, (val) => {
    values.major = val;
    commit();
  });
  const selectBox = el("div", { class: "param-selects" }, [
    cohortField.row,
    majorField.row,
  ]);

  const advanced = el("details", { class: "param-advanced" }, [
    el("summary", { text: "Advanced" }),
    caseField.row,
    table,
    sliderBox,
  ]);
  const body = el("div", { class: "param-body" }, [selectBox, advanced]);
  container.classList.toggle("collapsed", collapsed);
  container.replaceChildren(header, body);

  toggleBtn.addEventListener("click", () => {
    collapsed = !collapsed;
    container.classList.toggle("collapsed", collapsed);
    toggleBtn.textContent = collapsed ? "+" : "−";
    toggleBtn.setAttribute("aria-expanded", String(!collapsed));
  });

  function syncCaseOptions(cases) {
    if (!Array.isArray(cases) || !cases.length) return;
    caseOptions = cases.map((c) => ({
      value: String(c.id),
      label: c.name || `Test Case ${c.id}`,
      cohort: c.cohort,
    }));
    if (new URLSearchParams(window.location.search).get("case") === "imported" &&
        !caseOptions.some((option) => option.value === "imported")) {
      caseOptions.push({ value: "imported", label: "Imported courses" });
    }
    caseField.select.replaceChildren(
      ...caseOptions.map((opt) =>
        el("option", { attrs: { value: opt.value }, text: opt.label }),
      ),
    );
  }

  function syncInputs() {
    caseField.select.value = values.case;
    cohortField.select.value = values.cohort;
    majorField.select.value = values.major;
    for (const def of SLIDER_DEFS) {
      const entry = sliders.get(def.key);
      entry.input.value = String(values[def.key]);
      entry.valueEl.textContent = String(values[def.key]);
    }
    const activeId = matchingPresetId(values);
    const activePreset = PARAM_PRESETS.find((p) => p.id === activeId);
    badge.textContent = activePreset ? activePreset.label : "Custom";
    for (const [id, row] of rows.entries()) {
      row.classList.toggle("active", id === activeId);
    }
  }

  function commit() {
    const url = new URL(window.location.href);
    url.searchParams.set("case", values.case);
    url.searchParams.set("cohort", values.cohort);
    url.searchParams.set("major", values.major);
    url.searchParams.delete("cn");
    for (const key of PARAM_KEYS) {
      url.searchParams.set(key, String(values[key]));
    }
    history.replaceState(null, "", url);
    onApply();
  }

  syncInputs();

  function setSelection(partial = {}) {
    if (partial.case != null && partial.case !== values.case) {
      values.case = partial.case;
      const matched = caseOptions.find((c) => c.value === partial.case);
      if (matched?.cohort != null) values.cohort = String(matched.cohort);
      clearStudiedUrlParams();
    }
    if (partial.cohort != null) values.cohort = String(partial.cohort);
    if (partial.major != null) values.major = partial.major;
    syncInputs();
    commit();
  }

  return {
    getSelection: () => ({ case: values.case, cohort: values.cohort, major: values.major }),
    getSelectOptions: () => ({
      cases: caseOptions,
      cohorts: COHORT_OPTIONS,
      majors: MAJOR_OPTIONS,
    }),
    setSelection,
    sync(limits) {
      syncCaseOptions(limits?.cases);
      values = readValuesFromUrlAndLimits(limits);
      syncInputs();
    },
  };
}
