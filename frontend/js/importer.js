import { el } from "./dom.js";
import { parseExportedPlan, savePlanFile } from "./plan_export.js";

const COURSE_CODE_RE = /\b([A-Z]{2,4}\d{4,5})\b/i;

function normalizeText(value) {
  return String(value || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/đ/gi, "d")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, " ")
    .trim();
}

function buildCatalogMaps(courses = []) {
  const byId = new Map();
  const byName = new Map();
  for (const c of courses) {
    if (!c?.id) continue;
    const id = String(c.id).trim().toUpperCase();
    byId.set(id, id);
    if (c.name) {
      byName.set(normalizeText(c.name), id);
    }
  }
  return { byId, byName };
}

function resolveCourseId(rawCourse, maps) {
  const text = String(rawCourse || "").trim();
  if (!text) return null;

  const codeMatch = text.match(COURSE_CODE_RE);
  if (codeMatch) {
    return codeMatch[1].toUpperCase();
  }

  const norm = normalizeText(text);
  if (maps.byName.has(norm)) {
    return maps.byName.get(norm);
  }
  return null;
}

function isPassingScore(scoreRaw, noteRaw = "") {
  const note = normalizeText(noteRaw);
  if (note.includes("rot") || note.includes("khong dat") || note.includes("cam thi")) {
    return false;
  }
  if (scoreRaw === undefined || scoreRaw === null || String(scoreRaw).trim() === "") {
    return true;
  }
  const str = String(scoreRaw).trim().replace(",", ".");
  const num = Number(str);
  if (Number.isFinite(num)) {
    return num >= 5.0;
  }
  const norm = normalizeText(str);
  return ["dat", "pass", "passed", "mien", "m", "true", "1"].includes(norm);
}

function semesterSortKey(semRaw) {
  const s = String(semRaw || "").trim();
  const nums = (s.match(/\d+/g) || []).map(Number);
  if (!nums.length) return [9999, 99, s];
  const years = nums.filter((n) => n >= 2000 && n <= 2100);
  const shortYears = nums.filter((n) => n >= 15 && n <= 99);
  const year = years.length ? years[0] : shortYears.length ? 2000 + shortYears[0] : 0;
  const termCandidates = nums.filter((n) => n >= 1 && n <= 4);
  const term = termCandidates.length ? termCandidates[0] : 1;
  return [year, term, s];
}

function assignTermNumbers(entries) {
  const distinctSemesters = [...new Set(entries.map((e) => e.semester).filter(Boolean))];
  distinctSemesters.sort((a, b) => {
    const [ya, ta, sa] = semesterSortKey(a);
    const [yb, tb, sb] = semesterSortKey(b);
    return ya - yb || ta - tb || sa.localeCompare(sb);
  });
  const semToTerm = new Map(distinctSemesters.map((s, idx) => [s, idx + 1]));
  return entries.map((e) => ({
    ...e,
    term: e.term > 0 ? e.term : semToTerm.get(e.semester) || 1,
  }));
}

export function earliestPortalYear(rows) {
  let earliest = Infinity;
  for (const { semester } of entriesFromJson(rows).entries) {
    const [year] = semesterSortKey(semester);
    if (year >= 2000 && year <= 2100) earliest = Math.min(earliest, year);
  }
  return Number.isFinite(earliest) ? String(earliest) : null;
}

function parseCsvRows(text) {
  const clean = String(text || "").replace(/^\uFEFF/, "");
  const rows = [];
  let row = [];
  let field = "";
  let inQuotes = false;

  for (let i = 0; i < clean.length; i++) {
    const ch = clean[i];
    if (inQuotes) {
      if (ch === '"' && clean[i + 1] === '"') {
        field += '"';
        i++;
      } else if (ch === '"') {
        inQuotes = false;
      } else {
        field += ch;
      }
    } else if (ch === '"') {
      inQuotes = true;
    } else if (ch === ",") {
      row.push(field.trim());
      field = "";
    } else if (ch === "\n" || ch === "\r") {
      if (ch === "\r" && clean[i + 1] === "\n") i++;
      row.push(field.trim());
      if (row.some((cell) => cell !== "")) rows.push(row);
      row = [];
      field = "";
    } else {
      field += ch;
    }
  }
  row.push(field.trim());
  if (row.some((cell) => cell !== "")) rows.push(row);
  return rows;
}

function entriesFromCsv(text) {
  const rows = parseCsvRows(text);
  if (!rows.length) return [];

  const headerNorm = rows[0].map(normalizeText);
  const findCol = (candidates) =>
    headerNorm.findIndex((h) => candidates.some((c) => h === c || h.includes(c)));

  const colCourse = findCol(["ma hoc phan", "ma mon", "mon hoc", "course", "id", "hoc phan"]);
  const colSem = findCol(["hoc ky", "semester", "ky"]);
  const colTerm = findCol(["term"]);
  const colScore = findCol(["diem", "score", "grade"]);
  const colNote = findCol(["ghi chu", "note", "status"]);

  const hasHeader = colCourse !== -1 || colSem !== -1 || colScore !== -1;
  const startIdx = hasHeader ? 1 : 0;
  const entries = [];

  for (let i = startIdx; i < rows.length; i++) {
    const r = rows[i];
    if (!r.length) continue;
    if (hasHeader) {
      const course = colCourse !== -1 ? r[colCourse] : r[0];
      if (!course || normalizeText(course).startsWith("diem trung binh")) continue;
      entries.push({
        course,
        semester: colSem !== -1 ? r[colSem] : "",
        term: colTerm !== -1 ? parseInt(r[colTerm], 10) || 0 : 0,
        score: colScore !== -1 ? r[colScore] : undefined,
        note: colNote !== -1 ? r[colNote] : "",
      });
    } else {
      const course = r[0];
      const second = r[1];
      const termNum = second && /^\d+$/.test(second) ? parseInt(second, 10) : 0;
      entries.push({
        course,
        semester: termNum ? "" : second || "",
        term: termNum,
        score: r[2],
        note: r[3] || "",
      });
    }
  }
  return entries;
}

function entriesFromJson(parsed) {
  let cohort = null;
  const entries = [];

  if (Array.isArray(parsed)) {
    for (const item of parsed) {
      if (typeof item === "string") {
        entries.push({ course: item, semester: "", term: 1 });
      } else if (item && typeof item === "object") {
        entries.push({
          course: item.id ?? item.course ?? item.c ?? item.ma_hoc_phan ?? item.name ?? "",
          semester: item.semester ?? item.s ?? item.hoc_ky ?? "",
          term: Number(item.term ?? item.t ?? 0) || 0,
          score: item.score ?? item.g ?? item.diem,
          note: item.note ?? item.n ?? "",
        });
      }
    }
    return { entries, cohort };
  }

  if (parsed && typeof parsed === "object") {
    if (parsed.cohort != null && Number.isFinite(Number(parsed.cohort))) {
      cohort = Number(parsed.cohort);
    }
    const map = parsed.completed_courses ?? parsed.passed_courses ?? parsed.courses ?? parsed;
    if (Array.isArray(map)) {
      return { ...entriesFromJson(map), cohort };
    }
    if (map && typeof map === "object") {
      for (const [key, val] of Object.entries(map)) {
        if (["case_id", "name", "cohort", "failed_courses"].includes(key)) continue;
        if (typeof val === "number" || typeof val === "string") {
          entries.push({ course: key, semester: "", term: Math.max(1, Number(val) || 1) });
        } else if (val && typeof val === "object") {
          entries.push({
            course: key,
            semester: val.semester ?? "",
            term: Number(val.term ?? 1) || 1,
            score: val.score,
            note: val.note ?? "",
          });
        }
      }
    }
    const failedObj = parsed.failed_courses;
    if (failedObj && typeof failedObj === "object" && !Array.isArray(failedObj)) {
      for (const [key, val] of Object.entries(failedObj)) {
        const term = typeof val === "object" ? Number(val?.term ?? 1) || 1 : Math.max(1, Number(val) || 1);
        entries.push({
          course: key,
          semester: typeof val === "object" ? (val?.semester ?? "") : "",
          term,
          score: 0,
          note: "rot",
        });
      }
    }
  }
  return { entries, cohort };
}

/**
 * Parse studied data from JSON, CSV, or an array of bookmarklet rows.
 * Returns { completedMap, cohort, matchedCount, skippedFailed, unmatched }.
 */
export function parseStudiedData(input, coursesCatalog = [], { fileName = "" } = {}) {
  const maps = buildCatalogMaps(coursesCatalog);
  let entries = [];
  let cohort = null;

  if (typeof input === "string") {
    const trimmed = input.trim().replace(/^\uFEFF/, "");
    const looksJson =
      fileName.toLowerCase().endsWith(".json") ||
      trimmed.startsWith("{") ||
      trimmed.startsWith("[");
    if (looksJson) {
      const parsed = JSON.parse(trimmed);
      ({ entries, cohort } = entriesFromJson(parsed));
    } else {
      entries = entriesFromCsv(trimmed);
    }
  } else {
    ({ entries, cohort } = entriesFromJson(input));
  }

  const withTerms = assignTermNumbers(entries);
  const completedMap = {};
  const failedMap = {};
  const unmatched = [];
  let skippedFailed = 0;
  let hasCatalogMatch = false;

  for (const item of withTerms) {
    const cid = resolveCourseId(item.course, maps);
    if (!cid) {
      if (item.course) unmatched.push(String(item.course));
      continue;
    }
    if (maps.byId.has(cid)) hasCatalogMatch = true;
    if (!isPassingScore(item.score, item.note)) {
      skippedFailed++;
      failedMap[cid] = Math.max(failedMap[cid] || 0, item.term || 1);
      continue;
    }
    completedMap[cid] = Math.max(completedMap[cid] || 0, item.term || 1);
  }

  for (const cid of Object.keys(completedMap)) {
    delete failedMap[cid];
  }

  return {
    completedMap,
    failedMap,
    cohort,
    matchedCount: Object.keys(completedMap).length,
    failedCount: Object.keys(failedMap).length,
    hasCatalogMatch,
    skippedFailed,
    unmatched,
  };
}

/**
 * Build a 1-click bookmarklet using dtrung98/GPABookmarklet's ASP.NET PostBack principle:
 * fetches SinhVien.aspx?pid=211, submits '--Tất cả--', parses #tbDiemThiGK, and opens the planner.
 */
export function buildBookmarkletHref(appOrigin = window.location.origin, appPath = "/") {
  const code = `(async()=>{
if(!/(?:new-)?portal\\d*\\.hcmus\\.edu\\.vn$/i.test(location.hostname)){
alert("Please open new-portal3.hcmus.edu.vn and log in first.");return;
}
const u="/SinhVien.aspx?pid=211";
const getDoc=async()=>{
if(location.pathname.toLowerCase().includes("sinhvien.aspx")&&location.search.includes("pid=211")&&document.getElementById("aspnetForm"))return document;
const r=await fetch(u,{credentials:"include"});
return new DOMParser().parseFromString(await r.text(),"text/html");
};
const d=await getDoc();
const f=d.getElementById("aspnetForm");
if(!f){alert("Could not find portal form. Please make sure you are logged in.");return;}
const p=new URLSearchParams(new FormData(f));
const base="ctl00$ContentPlaceHolder1$ctl00$";
p.set(base+"cboNamHoc_gvDKHPLichThi$ob_CbocboNamHoc_gvDKHPLichThiTB","--Tất cả--");
p.set(base+"cboNamHoc_gvDKHPLichThi$ob_CbocboNamHoc_gvDKHPLichThiSIS","0");
p.set(base+"cboNamHoc_gvDKHPLichThi","0");
p.set(base+"cboHocKy_gvDKHPLichThi$ob_CbocboHocKy_gvDKHPLichThiTB","0");
p.set(base+"cboHocKy_gvDKHPLichThi$ob_CbocboHocKy_gvDKHPLichThiSIS","0");
p.set(base+"cboHocKy_gvDKHPLichThi","");
p.set(base+"btnXemDiemThi","Xem Kết Quả Học Tập");
const res=await fetch(u,{method:"POST",credentials:"include",body:p});
const doc=new DOMParser().parseFromString(await res.text(),"text/html");
const rows=[...doc.querySelectorAll("table[id='tbDiemThiGK'] tbody tr")].map(tr=>{
const td=tr.querySelectorAll("td");
if(td.length<6)return null;
return{s:td[0].textContent.trim(),c:td[1].textContent.trim(),g:td[5].textContent.trim(),n:td[6]?td[6].textContent.trim():""};
}).filter(Boolean);
if(!rows.length){alert("No course results found. Please navigate to Tra cứu Kết quả học tập.");return;}
window.open(${JSON.stringify(appOrigin + appPath)}+"\\x23imported="+encodeURIComponent(JSON.stringify(rows)),"_blank");
})().catch(e=>alert("Import error: "+e.message));`;
  return "javascript:" + code.replace(/\n+/g, "");
}

export function initImporter(
  modalEl,
  { getCatalog, getPlanData, onImport, onImportPlan, onClear, hasImported, settings, theme },
) {
  if (!modalEl) return { open: () => {}, close: () => {}, setStatus: () => {}, confirmPortal: async () => false };

  const bookmarkletHref = buildBookmarkletHref();
  const statusEl = el("div", { class: "import-status", attrs: { role: "status", hidden: "" } });
  const clearBtn = el("button", {
    class: "pill-btn import-clear-btn",
    attrs: { type: "button", hidden: "" },
    text: "Clear imported courses",
  });

  const fileInput = el("input", {
    attrs: {
      type: "file",
      accept: ".json,.csv,application/json,text/csv",
      class: "sr-only",
    },
  });

  const dropzone = el("label", { class: "import-dropzone" }, [
    fileInput,
    el("strong", { text: "Choose or drop a .json / .csv file" }),
    el("span", {
      text: "Supports exported plan JSON, test_case JSON, GPABookmarklet GPA.csv, or simple course_id,term CSV",
    }),
  ]);

  const bookmarkLink = el("a", {
    class: "bookmarklet-pill",
    attrs: { href: bookmarkletHref, draggable: "true", title: "Drag to bookmarks bar" },
    text: "HCMUS Import Courses",
  });
  bookmarkLink.addEventListener("click", (e) => {
    e.preventDefault();
    setStatus("Drag this button to your bookmarks bar, then click it while logged into new-portal3.hcmus.edu.vn.", "info");
  });

  const copyBtn = el("button", {
    class: "pill-btn",
    attrs: { type: "button" },
    text: "Copy bookmarklet code",
  });
  copyBtn.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(bookmarkletHref);
      setStatus("Bookmarklet code copied! Create a new bookmark and paste it as the URL.", "success");
    } catch {
      setStatus("Could not copy automatically — drag the button to your bookmarks bar instead.", "error");
    }
  });

  const closeBtn = el("button", {
    class: "modal-close-btn",
    attrs: { type: "button", "aria-label": "Close import dialog" },
    text: "×",
  });

  const settingSelects = [];
  let portal = null;
  const makeSetting = (key, label, optionsKey) => {
    const select = el("select", { class: "param-select", attrs: { "aria-label": label } });
    select.addEventListener("change", () => {
      if (!portal) settings?.onChange({ [key]: select.value });
    });
    settingSelects.push({ key, select, optionsKey });
    return el("label", { class: "param-select-field param-select-field-full" }, [
      el("span", { class: "param-slider-label", text: label }),
      select,
    ]);
  };
  // Theme menu: same field style as the settings below, always first in the popup.
  const themeSelect = el("select", { class: "param-select", attrs: { "aria-label": "Theme" } });
  themeSelect.addEventListener("change", () => theme?.onChange(themeSelect.value));
  const themeSection = theme
    ? el("section", { class: "import-section" }, [
        el("h3", { text: "Theme" }),
        el("div", { class: "param-selects" }, [
          el("label", { class: "param-select-field param-select-field-full" }, [
            el("span", { class: "param-slider-label", text: "Look & layout" }),
            themeSelect,
          ]),
        ]),
      ])
    : null;

  const portalHint = el("p", {
    class: "import-help portal-prompt",
    attrs: { hidden: "" },
    text: "Confirm your cohort and specialization to import your portal courses.",
  });
  const confirmBtn = el("button", {
    class: "pill-btn portal-confirm",
    attrs: { type: "button", hidden: "" },
    text: "Confirm and import",
  });
  const settingsSection = settings
    ? el("section", { class: "import-section" }, [
        el("h3", { text: "Cohort & specialization" }),
        portalHint,
        el("div", { class: "param-selects" }, [
          makeSetting("cohort", "Cohort", "cohorts"),
          makeSetting("major", "Specialization", "majors"),
        ]),
        confirmBtn,
      ])
    : null;

  function refreshTheme() {
    if (!theme) return;
    themeSelect.replaceChildren(
      ...theme.getOptions().map((opt) => el("option", { attrs: { value: opt.value }, text: opt.label })),
    );
    themeSelect.value = theme.getValue();
  }

  function refreshSettings() {
    if (!settings) return;
    const options = settings.getOptions();
    const current = settings.getValues();
    for (const { key, select, optionsKey } of settingSelects) {
      select.replaceChildren(
        ...(options[optionsKey] || []).map((opt) =>
          el("option", { attrs: { value: opt.value }, text: opt.label }),
        ),
      );
      select.value = current[key];
    }
  }

  const saveBtn = el("button", { class: "pill-btn", attrs: { type: "button" }, text: "Save plan (.json)" });
  const printBtn = el("button", { class: "pill-btn", attrs: { type: "button" }, text: "Print / Save as PDF" });

  saveBtn.addEventListener("click", () => {
    const data = getPlanData?.();
    if (data?.stale) {
      setStatus("Rebuild with current rules before saving this plan.", "error");
      return;
    }
    if (!["OPTIMAL", "FEASIBLE"].includes(data?.status)) {
      setStatus("There is no plan to save yet.", "error");
      return;
    }
    setStatus(`Saved ${savePlanFile(data)}. Load it in box 2 to get this plan back.`, "success");
  });
  printBtn.addEventListener("click", () => window.print());

  const dialog = el("div", { class: "import-dialog", attrs: { role: "dialog", "aria-modal": "true" } }, [
    el("div", { class: "import-dialog-header" }, [
      el("h2", { text: "Menu · Import & Export" }),
      closeBtn,
    ]),
    el("section", { class: "import-section" }, [
      el("h3", { text: "1. One-click Portal Bookmarklet" }),
      el("p", {
        class: "import-help",
        text: "Drag the button below to your bookmarks bar once. While logged into new-portal3.hcmus.edu.vn, click it to automatically fetch all semesters and open your plan here.",
      }),
      el("div", { class: "import-actions" }, [bookmarkLink, copyBtn]),
    ]),
    ...(settingsSection ? [settingsSection] : []),
    el("section", { class: "import-section" }, [
      el("h3", { text: "2. Open Courses or Saved Plan (.json / .csv)" }),
      dropzone,
    ]),
    el("section", { class: "import-section" }, [
      el("h3", { text: "3. Save or print your plan" }),
      el("p", { class: "import-help", text: "Save: a file with your whole plan, including pins and removed courses." }),
      el("p", { class: "import-help", text: "Print: a clean table by term (Ctrl+P works too)." }),
      el("div", { class: "import-actions" }, [saveBtn, printBtn]),
    ]),
    statusEl,
    ...(themeSection ? [themeSection] : []),
    el("div", { class: "import-footer" }, [clearBtn]),
  ]);

  modalEl.replaceChildren(dialog);

  function setStatus(message, kind = "info") {
    if (!message) {
      statusEl.hidden = true;
      return;
    }
    statusEl.textContent = message;
    statusEl.dataset.kind = kind;
    statusEl.hidden = false;
  }

  async function handleFile(file) {
    if (!file) return;
    try {
      const text = await file.text();
      const trimmed = text.trim().replace(/^\uFEFF/, "");
      const looksJson =
        file.name.toLowerCase().endsWith(".json") ||
        trimmed.startsWith("{") ||
        trimmed.startsWith("[");
      if (looksJson && onImportPlan) {
        const parsed = JSON.parse(trimmed);
        const exportedPlan = parseExportedPlan(parsed);
        if (exportedPlan) {
          const restored = await onImportPlan(exportedPlan, file.name);
          refreshSettings();
          clearBtn.hidden = !hasImported();
          if (restored?.stale) setStatus("Saved plan needs review", "error");
          else setStatus(`Restored planned roadmap from ${file.name}.`, "success");
          return;
        }
      }
      const result = parseStudiedData(text, getCatalog(), { fileName: file.name });
      if (!result.matchedCount && !result.failedCount) {
        setStatus("No studied courses could be matched from that file.", "error");
        return;
      }
      await onImport(result, file.name);
      const extra = result.failedCount ? ` (${result.failedCount} failed — retake enabled)` : "";
      setStatus(`Loaded ${result.matchedCount} passed courses from ${file.name}${extra}.`, "success");
      clearBtn.hidden = false;
    } catch (err) {
      setStatus(`Could not parse file: ${err.message}`, "error");
    }
  }

  let pendingFiles = Promise.resolve();
  function enqueueFile(file) {
    pendingFiles = pendingFiles.then(() => handleFile(file));
  }

  fileInput.addEventListener("change", () => {
    enqueueFile(fileInput.files?.[0]);
    fileInput.value = "";
  });

  dropzone.addEventListener("dragover", (e) => {
    e.preventDefault();
    dropzone.classList.add("dragover");
  });
  dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
  dropzone.addEventListener("drop", (e) => {
    e.preventDefault();
    dropzone.classList.remove("dragover");
    enqueueFile(e.dataTransfer?.files?.[0]);
  });

  clearBtn.addEventListener("click", async () => {
    await onClear();
    clearBtn.hidden = true;
    setStatus("Cleared imported courses; reverted to selected test case.", "info");
  });

  const close = () => {
    if (confirmBtn.disabled) return;
    if (portal) finishPortal(false);
    modalEl.hidden = true;
    document.getElementById("importBtn")?.focus();
  };
  const open = () => {
    refreshTheme();
    refreshSettings();
    clearBtn.hidden = !hasImported();
    modalEl.hidden = false;
  };

  closeBtn.addEventListener("click", close);
  modalEl.addEventListener("click", (e) => {
    if (e.target === modalEl) close();
  });
  window.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !modalEl.hidden) close();
  });

  function finishPortal(imported) {
    const { resolve, inactive } = portal;
    portal = null;
    for (const node of inactive) node.inert = false;
    portalHint.hidden = confirmBtn.hidden = true;
    dialog.insertBefore(statusEl, themeSection || dialog.lastElementChild);
    resolve(imported);
  }

  function confirmPortal(submit, rows = []) {
    open();
    const inactive = [
      ...Array.from(modalEl.parentElement.children).filter(node => node !== modalEl),
      ...Array.from(dialog.children).filter(node =>
        node !== settingsSection && node !== dialog.firstElementChild && node !== statusEl),
    ].filter(node => !node.inert);
    for (const node of inactive) node.inert = true;
    settingsSection.append(statusEl);
    if (submit) {
      const cohortSelect = settingSelects.find(field => field.key === "cohort").select;
      const supported = new Set(Array.from(cohortSelect.options, option => option.value));
      const query = new URLSearchParams(window.location.search);
      const explicit = query.get("cohort");
      const earliest = earliestPortalYear(rows);
      if (supported.has(explicit)) cohortSelect.value = explicit;
      else if (supported.has(earliest)) cohortSelect.value = earliest;
      portalHint.hidden = confirmBtn.hidden = false;
      cohortSelect.focus();
    } else {
      setStatus("Invalid portal data. Run the bookmarklet again.", "error");
      closeBtn.focus();
    }
    return new Promise(resolve => { portal = { submit, resolve, inactive }; });
  }

  confirmBtn.addEventListener("click", async () => {
    if (!portal?.submit || confirmBtn.disabled) return;
    confirmBtn.disabled = closeBtn.disabled = true;
    for (const { select } of settingSelects) select.disabled = true;
    setStatus("Importing portal courses…");
    try {
      const choices = Object.fromEntries(settingSelects.map(({ key, select }) => [key, select.value]));
      const message = await portal.submit(choices);
      finishPortal(true);
      clearBtn.hidden = false;
      setStatus(message, "success");
    } catch (error) {
      setStatus(error.message, "error");
    } finally {
      confirmBtn.disabled = closeBtn.disabled = false;
      for (const { select } of settingSelects) select.disabled = false;
      if (portal) confirmBtn.focus();
      else close();
    }
  });

  return { open, close, setStatus, confirmPortal };
}
