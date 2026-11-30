import { parseStudiedData } from "../js/importer.js";
import { getEligibleCoursesForTerm, getValidPinTerms } from "../js/model.js";
import { t, setLang, getLang, translatePage } from "./i18n.js";
import { THEMES, MAIN_URL, saveTheme } from "../js/theme.js";

const $ = (id) => document.getElementById(id);
const MAJORS = ["cntt", "ktpm", "khmt", "attt", "httt", "khdl", "cngt", "mmt", "tgmt"];

const state = { savedCase: null, data: null, pins: {}, excluded: new Set(), completed: null, cohort: null, open: new Set(), busy: false, view: location.hash === "#groups" ? "groups" : "terms", picking: null, error: null, openGroups: new Set(location.hash === "#groups" ? ["CN_TC", "DC_TC_TOAN"] : []) };

const GROUPS = ["DC_LLCT_BB", "DC_KHXH_TC", "DC_TOANTIN_BB", "DC_TC_TOAN", "DC_TC_KHTN", "CSN_BB", "CN_BB", "CN_TC", "CN_TD", "TN_TC"];
const groupName = (id) => (GROUPS.includes(id) ? t("g_" + id) : id);

function el(tag, props = {}, ...kids) {
  const node = Object.assign(document.createElement(tag), props);
  for (const k of kids) if (k != null) node.append(k);
  return node;
}

const reasonText = (r) => t("r_" + r.code, { ...r, courses: (r.courses || []).join(", ") });

const STORE_KEY = "ctplanner.v1";
const isOk = (data) => ["OPTIMAL", "FEASIBLE"].includes(data?.status);

// Keep the user's work across reloads. Storage can be blocked or hold bad data, so never trust it.
function persist() {
  try {
    localStorage.setItem(STORE_KEY, JSON.stringify({
      case: $("case").value, program: $("program").value, major: $("major").value,
      min: $("min").value, max: $("max").value, terms: $("terms").value,
      pins: state.pins, excluded: [...state.excluded], completed: state.completed, cohort: state.cohort, view: state.view,
    }));
  } catch { /* storage blocked or full: the plan still works, it just won't be remembered */ }
}

function clearSaved() {
  try { localStorage.removeItem(STORE_KEY); } catch { /* ignore */ }
}

function restore() {
  let saved;
  try { saved = JSON.parse(localStorage.getItem(STORE_KEY) || "null"); } catch { saved = null; }
  if (!saved || typeof saved !== "object") return false;
  const isMap = (m) => m && typeof m === "object" && !Array.isArray(m) && Object.values(m).every(Number.isFinite);
  state.savedCase = typeof saved.case === "string" ? saved.case : null;
  if (["clc", "dai_tra", "tieng_anh"].includes(saved.program)) $("program").value = saved.program;
  if (MAJORS.includes(saved.major)) $("major").value = saved.major;
  for (const k of ["min", "max", "terms"]) if (/^\d{1,3}$/.test(String(saved[k] ?? ""))) $(k).value = saved[k];
  if (isMap(saved.pins)) state.pins = saved.pins;
  if (Array.isArray(saved.excluded)) state.excluded = new Set(saved.excluded.filter((x) => typeof x === "string"));
  if (isMap(saved.completed)) state.completed = saved.completed;
  if (Number.isFinite(saved.cohort)) state.cohort = saved.cohort;
  if (saved.view === "groups" || saved.view === "terms") state.view = saved.view;
  return Boolean(state.savedCase || Object.keys(state.pins).length || state.excluded.size || state.completed);
}

async function boot() {
  const restored = restore();
  await load();
  if (restored && !isOk(state.data)) {
    // The remembered choices no longer give a valid plan: start clean instead of getting stuck.
    state.pins = {}; state.excluded.clear(); state.completed = null; state.cohort = null; state.savedCase = null;
    $("case").value = "2";
    clearSaved();
    await load();
    show("warn", t("restore_failed"));
  }
}

function params() {
  const p = new URLSearchParams();
  p.set("case", $("case").value || state.savedCase || "2");
  p.set("program", $("program").value);
  p.set("major", $("major").value);
  for (const key of ["min", "max", "terms"]) if ($(key).value) p.set(key, $(key).value);
  if (state.completed) p.set("completed", Object.entries(state.completed).map(([id, t]) => `${id}:${t}`).join(","));
  if (state.cohort != null) p.set("cohort", state.cohort);
  const pins = Object.entries(state.pins).map(([id, t]) => `${id}:${t}`).join(",");
  if (pins) p.set("pin", pins);
  if (state.excluded.size) p.set("exclude", [...state.excluded].join(","));
  return p;
}

function show(kind, ...lines) {
  const box = $("message");
  box.hidden = !lines.length;
  box.className = kind;
  box.replaceChildren(...lines.map((l) => el("div", { textContent: l })));
}

// Run a user edit (pin, exclude...) and keep the previous plan if the new one cannot be built.
function change(edit, at) {
  const before = { pins: { ...state.pins }, excluded: new Set(state.excluded), at };
  state.error = null;
  edit();
  return load(before, "toast_updated");
}

async function load(rollback, toastKey) {
  if (state.busy) return;
  state.busy = true;
  $("plan").style.opacity = "0.5";
  try {
    const res = await fetch(`/api/run?${params()}`);
    const data = await res.json();
    if (!res.ok) throw new Error(data.error || t("http_err", { n: res.status }));
    if (!["OPTIMAL", "FEASIBLE"].includes(data.status) && rollback && state.data) {
      const d = data.diagnostics;
      toast(t("toast_not_applied"), "error");
      return fail(rollback, [t("not_applied"), ...[d?.headline, ...(d?.items || [])].filter(Boolean)]);
    }
    state.data = data;
    if (!$("case").options.length) fillCases(data);
    render();
    if (isOk(data)) persist();
    if (toastKey) {
      const ok = ["OPTIMAL", "FEASIBLE"].includes(data.status);
      toast(t(ok ? toastKey : "toast_failed"), ok ? "ok" : "error");
    }
  } catch (e) {
    toast(t("toast_failed"), "error");
    if (rollback && state.data) return fail(rollback, [t("cant_build", { e: e.message })]);
    show("error", t("cant_build", { e: e.message }));
  } finally {
    state.busy = false;
    $("plan").style.opacity = "";
  }
}

// Put the error where the user was working (the course row or the term), not at the top of the page.
function fail(rollback, lines) {
  state.pins = rollback.pins;
  state.excluded = rollback.excluded;
  state.error = { at: rollback.at, lines };
  render();
  document.querySelector(".inline-error")?.scrollIntoView({ block: "nearest" });
}

function errorBox() {
  const close = el("button", { type: "button", className: "icon always", title: t("close"), textContent: "✕" });
  close.addEventListener("click", () => { state.error = null; render(); });
  return el("div", { className: "inline-error", role: "alert" },
    el("div", {}, ...state.error.lines.map((l) => el("div", { textContent: l }))), close);
}
const errorAt = (key, value) => state.error?.at?.[key] === value;

let toastTimer;
function toast(message, kind = "ok") {
  const box = $("toast");
  box.textContent = message;
  box.className = kind;
  box.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { box.hidden = true; }, kind === "ok" ? 3000 : 6000);
}

function fillCases(data) {
  $("case").replaceChildren(...data.cases.map((c) => el("option", { value: c.id, textContent: c.name })));
  $("case").value = data.case_id;
}

function render() {
  const { data } = state;
  const d = data.diagnostics;
  if (d) {
    const lines = [d.headline, ...(d.items || []), ...(d.suggestions || [])].filter(Boolean);
    show(data.status === "OPTIMAL" || data.status === "FEASIBLE" ? "warn" : "error", ...lines);
  } else if (data.warnings?.length) {
    show("warn", t("cycle"));
  } else {
    show("ok");
    $("message").hidden = true;
  }

  const courses = data.courses.filter((c) => c.term != null);
  const passed = courses.filter((c) => c.passed);
  const planned = courses.filter((c) => !c.passed);
  const sum = (list) => list.reduce((s, c) => s + c.credits, 0);
  const lastTerm = Math.max(0, ...planned.map((c) => c.term));
  const firstPlan = planned.length ? Math.min(...planned.map((c) => c.term)) : 0;
  $("summary").textContent = planned.length
    ? t("summary", { c: sum(planned), n: lastTerm - firstPlan + 1, a: firstPlan, b: lastTerm, p: sum(passed) })
    : t("summary_done", { p: sum(passed) });

  const root = $("plan");
  root.replaceChildren();
  if (state.view === "groups") {
    root.append(...groupBlocks(data.courses));
  } else {
    if (passed.length) root.append(passedBlock(passed, sum(passed)));
    const terms = [...new Set(planned.map((c) => c.term))].sort((a, b) => a - b);
    for (const t of terms) root.append(termBlock(t, planned.filter((c) => c.term === t)));
  }
  for (const b of document.querySelectorAll(".tabs button")) b.setAttribute("aria-selected", b.dataset.view === state.view);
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
    const rows = list.flatMap((c) => courseRows(c, { mode: "groups" }));
    const box = el("details", { className: "term" },
      el("summary", {}, el("span", { textContent: groupName(id) }), el("span", { className: "sum", textContent: t("in_plan", { a: taken, b: list.length }) })),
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
  for (const c of rows) body.push(...courseRows(c, { note: t("term", { t: c.term }) }));
  return el("details", { className: "term" },
    el("summary", {}, el("span", { textContent: t("done_block", { n: list.length }) }), el("span", { className: "sum", textContent: t("credits", { n: credits }) })),
    el("table", {}, el("tbody", {}, ...body)));
}

function termBlock(term, list) {
  const rows = [];
  for (const c of [...list].sort((a, b) => a.id.localeCompare(b.id))) rows.push(...courseRows(c));
  const box = el("section", { className: "term" },
    el("h2", {}, el("span", { textContent: t("term", { t: term }) }), el("span", { className: "sum", textContent: t("credits", { n: list.reduce((s, c) => s + c.credits, 0) }) })),
    el("table", {}, el("tbody", {}, ...rows)));
  const add = el("button", { type: "button", className: "btn", textContent: t("add_btn") });
  add.addEventListener("click", () => openAddDialog(term));
  box.append(el("div", { className: "add" }, add));
  if (errorAt("term", term)) box.append(errorBox());
  return box;
}

function courseRows(c, { note, mode = "terms" } = {}) {
  const open = state.open.has(c.id);
  const gone = state.excluded.has(c.id);
  const pinned = c.id in state.pins;
  const actions = el("td", { className: "act" });
  const btn = (text, title, cls, fn) => {
    const b = el("button", { type: "button", className: "icon " + cls, title, textContent: text });
    b.addEventListener("click", fn);
    actions.append(b);
    return b;
  };
  const info = btn("i", t("why"), open ? "open" : "", () => { open ? state.open.delete(c.id) : state.open.add(c.id); render(); });
  info.setAttribute("aria-expanded", open);
  const validTerms = c.passed || gone ? [] : getValidPinTerms(c.id, state.data);
  if (!c.passed && !gone) {
    if (pinned) btn("📌", t("pinned_tip", { t: state.pins[c.id] }), "on", () => change(() => { delete state.pins[c.id]; }, { id: c.id }));
    else if (mode === "groups" && validTerms.length) btn("📌", t("pin_tip"), "", () => { state.picking = c.id; render(); });
    if (c.term != null) btn("✕", t("remove_tip"), "", () => change(() => { state.excluded.add(c.id); delete state.pins[c.id]; }, { id: c.id }));
  }

  let where = note || "";
  if (mode === "groups") {
    where = c.passed ? t("passed_in", { t: c.term }) : gone ? t("gone") : c.term != null ? t("term", { t: c.term }) : validTerms.length ? "" : t("no_offer");
  }
  const whereCell = el("td", { className: "where" });
  if (mode === "groups" && state.picking === c.id) {
    const pick = el("select", { "aria-label": t("pick_label") },
      el("option", { value: "", textContent: t("pick_term") }),
      ...validTerms.map((n) => el("option", { value: n, textContent: t("term", { t: n }) })));
    pick.addEventListener("change", () => { if (pick.value) { state.picking = null; change(() => { state.pins[c.id] = Number(pick.value); }, { id: c.id }); } });
    pick.addEventListener("blur", () => { if (state.picking === c.id) { state.picking = null; render(); } });
    whereCell.append(pick);
    queueMicrotask(() => pick.focus());
  } else {
    whereCell.textContent = pinned && mode === "groups" ? t("pinned_in", { t: state.pins[c.id] }) : where;
  }

  const rows = [el("tr", { className: c.passed || gone ? "passed" : "" },
    el("td", { className: "id", textContent: c.id }),
    el("td", { textContent: c.name + (mode === "terms" && note ? ` (${note})` : "") }),
    el("td", { className: "cr", textContent: t("cr", { n: c.credits }) }),
    mode === "groups" ? whereCell : null,
    actions)];
  if (open) {
    const lines = (c.reasons || []).map(reasonText);
    if (pinned) lines.unshift(t("you_pinned", { t: state.pins[c.id] }));
    rows.push(el("tr", { className: "why" }, el("td", { colSpan: 5 }, el("ul", {}, ...lines.map((l) => el("li", { textContent: l }))))));
  }
  if (errorAt("id", c.id) && mode !== "removed") rows.push(el("tr", {}, el("td", { colSpan: 5, className: "errcell" }, errorBox())));
  return rows;
}

function renderRemoved() {
  const box = $("removed");
  box.hidden = !state.excluded.size;
  if (box.hidden) return;
  const names = new Map(state.data.courses.map((c) => [c.id, c.name]));
  box.querySelector("summary").textContent = t("removed", { n: state.excluded.size });
  box.querySelector("ul").replaceChildren(...[...state.excluded].map((id) => {
    const undo = el("button", { type: "button", textContent: t("undo") });
    undo.addEventListener("click", () => change(() => { state.excluded.delete(id); }, { id }));
    return el("li", {}, `${id} ${names.get(id) ?? ""}`, undo, errorAt("id", id) ? errorBox() : null);
  }));
}

// Controls
for (const b of document.querySelectorAll(".tabs button")) b.addEventListener("click", () => { state.view = b.dataset.view; state.picking = null; state.error = null; if (state.data) { render(); persist(); } });
function fillMajors() {
  const keep = $("major").value;
  $("major").replaceChildren(...MAJORS.map((v) => el("option", { value: v, textContent: t("m_" + v) })));
  if (keep) $("major").value = keep;
}
function applyLanguage() {
  translatePage();
  fillMajors();
  $("lang").value = getLang();
  if ($("addDialog").open) $("addDialog").close();
  if (state.data) render();
}
$("lang").addEventListener("change", () => { setLang($("lang").value); applyLanguage(); });

// Theme menu: this page is the "simple" theme; the others live on the main page.
$("theme").replaceChildren(...THEMES.map((th) => el("option", { value: th.value, textContent: th.label })));
$("theme").value = "simple";
$("theme").addEventListener("change", () => {
  saveTheme($("theme").value);
  if ($("theme").value !== "simple") window.location.assign(MAIN_URL);
});
applyLanguage();
$("form").addEventListener("submit", (e) => { e.preventDefault(); state.pins = {}; state.excluded.clear(); load(undefined, "toast_built"); });
$("case").addEventListener("change", () => { state.completed = null; state.cohort = null; });
$("importBtn").addEventListener("click", () => $("importFile").click());
$("importFile").addEventListener("change", async (e) => {
  const file = e.target.files[0];
  e.target.value = "";
  if (!file) return;
  try {
    const r = parseStudiedData(await file.text(), state.data?.courses || [], { fileName: file.name });
    const known = new Set((state.data?.courses || []).map((c) => c.id));
    const kept = Object.fromEntries(Object.entries(r.completedMap).filter(([id]) => known.has(id)));
    const keptCount = Object.keys(kept).length;
    if (!keptCount) return show("error", t("no_match_file"));
    state.completed = kept;
    state.cohort = r.cohort;
    state.pins = {}; state.excluded.clear();
    await load(undefined, "toast_built");
    if (isOk(state.data)) show("ok", t("imported", { n: keptCount, f: file.name })); // else keep the solver's explanation visible
  } catch (err) {
    show("error", t("read_err", { e: err.message }));
  }
});

boot();

// Add-course dialog: only courses that can actually be taken in the chosen term.
const dialog = $("addDialog");
function openAddDialog(term) {
  const max = state.data.limits.max_credits;
  const used = state.data.courses.filter((c) => c.term === term).reduce((n, c) => n + c.credits, 0);
  const room = max - used;
  const all = getEligibleCoursesForTerm(term, state.data).filter((c) => !state.excluded.has(c.id) && c.credits <= room);
    const groupIds = [...new Set(all.map((c) => c.group_id))];
  $("addTitle").textContent = t("add_title", { t: term });
  const search = $("addSearch"), filter = $("addGroup"), list = $("addList");
  search.value = "";
  filter.replaceChildren(el("option", { value: "", textContent: t("all_groups") }),
    ...groupIds.map((id) => el("option", { value: id, textContent: groupName(id) })));
  const draw = () => {
    const q = search.value.trim().toLowerCase();
    const rows = all.filter((c) => (!filter.value || c.group_id === filter.value)
      && (!q || c.id.toLowerCase().includes(q) || c.name.toLowerCase().includes(q)));
    $("addCount").textContent = t("add_count", { n: rows.length, t: term, u: used, m: max });
    list.replaceChildren(...rows.map((c) => {
      const btn = el("button", { type: "button", className: "btn", textContent: t("add") });
      btn.addEventListener("click", () => { dialog.close(); change(() => { state.pins[c.id] = term; }, { term }); });
      return el("tr", {},
        el("td", { className: "id", textContent: c.id }),
        el("td", {}, c.name, el("div", { className: "sub", textContent: groupName(c.group_id) })),
        el("td", { className: "cr", textContent: t("cr", { n: c.credits }) }),
        el("td", { className: "where", textContent: c.term != null ? t("now_in", { t: c.term }) : "" }),
        el("td", { className: "act" }, btn));
    }));
    if (!rows.length) list.append(el("tr", {}, el("td", { colSpan: 5, textContent: t("no_match") })));
  };
  search.oninput = draw;
  filter.onchange = draw;
  draw();
  dialog.showModal();
  search.focus();
}
$("addClose").addEventListener("click", () => dialog.close());
dialog.addEventListener("click", (e) => { if (e.target === dialog) dialog.close(); });
