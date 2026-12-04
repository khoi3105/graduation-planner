// Page controller: owns the single `phase` and every transition between phases.
import { fetchPlan, peekLastPlan, peekPlan, prefetchPlan, typicalSolveMs } from "./api.js";
import { createCard, renderCategoryView, renderTermView } from "./cards.js";
import { Phase, PHASE_HINTS, REDUCED_MOTION } from "./config.js";
import { $ } from "./dom.js";
import { GraphView } from "./graph/view.js";
import { installGestures } from "./gestures.js";
import { diffTerms, guessPlan } from "./guess.js";
import { createSolveStatus, factsFrom, showSkeleton } from "./solving.js";
import {
  getEligibleCoursesForTerm,
  getValidPinTerms,
  shortCategory,
  summaryText,
} from "./model.js";
import { initParamPanel } from "./params.js";
import { initImporter, parseStudiedData } from "./importer.js";
import { buildSearchFromPlanParams, applySavedScheduleOverlay, meetsCurrentRules } from "./plan_export.js";
import { Revealer } from "./reveal.js";
import { THEMES, SIMPLE_URL, applyCssTheme, getTheme, saveTheme } from "./theme.js";
import { initSettings } from "./settings.js";
import { initPrintView } from "./print_view.js";
import {
  hideBanner,
  renderExcludeTray,
  renderPinTray,
  showBanner,
} from "./status.js";

const ui = {
  canvas: $("#courseCanvas"),
  categories: $("#categoryGroups"),
  terms: $("#termGroups"),
  graph: $("#graphGroups"),
  hint: $("#phaseHint"),
  count: $("#courseCount"),
  banner: $("#statusBanner"),
  pinTray: $("#pinTray"),
  excludeTray: $("#excludeTray"),
  viewBtn: $("#viewBtn"),
  graphBtn: $("#graphBtn"),
  importBtn: $("#importBtn"),
  importModal: $("#importModal"),
  hideUnselected: $("#hideUnselected"),
  showReasons: $("#showReasons"),
  paramPanel: $("#paramPanel"),
  solveStrip: $("#solveStrip"),
};

const state = {
  data: null,
  phase: Phase.CATEGORIES,
  locked: false, // true while a transition is settling; gestures are ignored
  refreshing: false, // a pin change is re-solving
  transition: 0, // id of the latest transition, so a stale one cannot unlock a newer one
  dirty: { categories: true, terms: true },
  termsHaveUnselected: false,
};

const revealer = new Revealer();
const solveStatus = createSolveStatus(ui.solveStrip);
// The graph's action bar passes itself as the "card": it carries data-id / data-term, which is all
// togglePin and toggleExclude read, so graph and card views share one code path.
const graphView = new GraphView(ui.graph, {
  onBack: () => goTo(Phase.CATEGORIES, { force: true }),
  getPrefs: () => ({ pins: currentPins(), excludes: new Set(currentExcludes()) }),
  onPin: (anchor) => togglePin(anchor),
  onExclude: (anchor) => toggleExclude(anchor),
});
const paramPanel = initParamPanel(ui.paramPanel, {
  onApply: () => applyPreferences({ subject: "parameter change" }),
});

function hasImportedCourses() {
  const params = new URLSearchParams(window.location.search);
  return params.has("completed") || params.has("passed") || params.has("failed");
}

function formatCompletedParam(completedMap) {
  return Object.entries(completedMap)
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([id, term]) => `${id}:${term}`)
    .join(",");
}

function setCourseHistory(url, { completedMap, failedMap = {} }) {
  const encoded = formatCompletedParam(completedMap);
  if (encoded) url.searchParams.set("completed", encoded);
  else url.searchParams.delete("completed");
  const encodedFailed = formatCompletedParam(failedMap);
  if (encodedFailed) url.searchParams.set("failed", encodedFailed);
  else url.searchParams.delete("failed");
  url.searchParams.delete("passed");
}

async function applyCompletedImport(result) {
  const url = new URL(window.location.href);
  setCourseHistory(url, result);
  const { cohort } = result;
  if (cohort != null) url.searchParams.set("cohort", String(cohort));
  history.replaceState(null, "", url);
  await applyPreferences({ subject: "imported courses" });
}

async function clearCompletedImport() {
  const url = new URL(window.location.href);
  if (url.searchParams.get("case") === "imported") url.searchParams.delete("case");
  url.searchParams.delete("completed");
  url.searchParams.delete("failed");
  url.searchParams.delete("passed");
  history.replaceState(null, "", url);
  await applyPreferences({ subject: "clear imported courses" });
}

async function applyPlanImport(plan) {
  const search = buildSearchFromPlanParams(plan.params || {});
  const nextUrl = `${window.location.pathname}${search}${window.location.hash || ""}`;
  state.importing = true;
  solveStatus.start({ expectedMs: typicalSolveMs(), facts: factsFrom(state.data), label: "Loading plan" });
  let finishNote = "";
  try {
    const freshData = await fetchPlan(search);
    const {
      data: overlaid,
      hasSavedSchedule,
      missingCourses,
      unofferedCourses,
      diffCount,
    } = applySavedScheduleOverlay(freshData, plan);

    const stale = missingCourses.length > 0 || unofferedCourses.length > 0 ||
      (plan.scheduleMap && !(await meetsCurrentRules(overlaid, search, plan.params.pin)));
    history.replaceState(null, "", nextUrl);
    state.data = stale ? {
      ...overlaid,
      stale: true,
      staleDetails: [
        ...(missingCourses.length ? [`Removed from curriculum: ${missingCourses.join(", ")}`] : []),
        ...(unofferedCourses.length ? [`No longer offered in saved term: ${unofferedCourses.join(", ")}`] : []),
      ],
    } : overlaid;
    document.body.classList.remove("draft");
    renderAll({ animate: false });

    if (!stale && hasSavedSchedule) {
      finishNote = diffCount > 0
        ? `Restored exact saved plan (${diffCount} course${diffCount > 1 ? "s" : ""} kept over fresh solve)`
        : "Restored saved plan (100% match)";
    }
    return state.data;
  } catch (error) {
    showBanner(ui.banner, {
      title: "Could not load imported plan",
      headline: error.message,
      actions: [{ label: "Dismiss", onClick: renderStatus }],
    });
    throw error;
  } finally {
    state.importing = false;
    solveStatus.finish(finishNote ? { note: finishNote } : {});
  }
}

function confirmedPlan() {
  return state.refreshing || state.importing || document.body.classList.contains("draft") ? null : state.data;
}

const importer = initImporter(ui.importModal, {
  getCatalog: () => state.data?.courses || [],
  getPlanData: confirmedPlan,
  onImport: applyCompletedImport,
  onImportPlan: applyPlanImport,
  onClear: clearCompletedImport,
  hasImported: hasImportedCourses,
  settings: {
    getOptions: () => paramPanel.getSelectOptions(),
    getValues: () => paramPanel.getSelection(),
    onChange: (partial) => paramPanel.setSelection(partial),
  },
});

// Bauhaus and Regular are one app in two stylesheets, so they swap live. The graph reads its theme
// colours each time it opens, and the settings button is only reachable outside the graph, so
// nothing else needs a redraw. Simple is its own page.
async function switchTheme(name) {
  if (name === getTheme()) return;
  if (name === "simple") {
    window.location.assign(SIMPLE_URL + (window.location.search || "?case=2&program=clc")); // hand over the plan on screen
    return;
  }
  saveTheme(name);
  await applyCssTheme(name);
}

initSettings({ themes: THEMES, getTheme, onTheme: switchTheme });
initPrintView(confirmedPlan);

function isFirstVisit() {
  // Pop the import menu up only when no parameter is set at all (empty query string).
  return [...new URLSearchParams(window.location.search).keys()].length === 0;
}

function playFlash() {
  if (REDUCED_MOTION) return;
  const flash = document.createElement("div");
  flash.className = "phase-flash";
  document.body.appendChild(flash);
  flash.addEventListener("animationend", () => flash.remove());
}

function goTo(next, { force = false, fromScroll = false } = {}) {
  if (next === state.phase || (state.locked && !force)) return;

  const id = ++state.transition;
  const unlock = () => {
    if (id === state.transition) state.locked = false;
  };
  state.locked = true;
  playFlash();

  if (state.phase === Phase.GRAPH) graphView.close();
  state.phase = next;
  document.body.dataset.phase = next;
  if (ui.hint) ui.hint.textContent = PHASE_HINTS[next];
  ui.viewBtn.textContent = next === Phase.TERMS ? "By category" : "By term";

  switch (next) {
    case Phase.GRAPH:
      window.scrollTo({ top: 0, behavior: "instant" });
      graphView.open(state.data).then(unlock);
      break;
    case Phase.TERMS:
      if (state.dirty.terms && state.data) {
        renderPhaseView(Phase.TERMS, { animate: false });
      }
      revealer.replay(ui.terms);
      // Scrolling up out of the categories continues from the bottom of the timeline; the button
      // starts at the top.
      window.scrollTo({
        top: fromScroll ? document.documentElement.scrollHeight - window.innerHeight : 0,
        behavior: "instant",
      });
      requestAnimationFrame(unlock);
      break;
    default:
      if (state.dirty.categories && state.data) {
        renderPhaseView(Phase.CATEGORIES, { animate: true });
      }
      window.scrollTo({ top: 0, behavior: "instant" });
      requestAnimationFrame(unlock);
  }
}

function bindControls() {
  ui.graphBtn.addEventListener("click", () => goTo(Phase.GRAPH));
  ui.importBtn?.addEventListener("click", () => importer.open());
  ui.viewBtn.addEventListener("click", () =>
    goTo(state.phase === Phase.TERMS ? Phase.CATEGORIES : Phase.TERMS),
  );
  for (const container of [ui.categories, ui.terms]) {
    container.addEventListener("click", (event) => {
      const pinBtn = event.target.closest(".pin-btn");
      if (pinBtn) {
        togglePin(pinBtn.closest(".course-card"));
        return;
      }
      const excludeBtn = event.target.closest(".exclude-btn");
      if (excludeBtn) {
        toggleExclude(excludeBtn.closest(".course-card"));
        return;
      }
    });
  }
  bindPrefetch();
  document.addEventListener("click", (event) => {
    const addCard = event.target.closest(".add-course-card");
    if (addCard) {
      const term = Number(addCard.dataset.term);
      if (term > 0) openAddCourseModal(term);
    }
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Enter" || event.key === " ") {
      const addCard = event.target.closest(".add-course-card");
      if (addCard) {
        event.preventDefault();
        const term = Number(addCard.dataset.term);
        if (term > 0) openAddCourseModal(term);
      }
    }
  });
  // The checkbox is the single source of truth: body classes are always derived from it.
  const bindToggle = (input, className) => {
    const sync = () => document.body.classList.toggle(className, input.checked);
    input.addEventListener("change", sync);
    sync(); // apply the initial state, whatever the browser restored
  };
  bindToggle(ui.hideUnselected, "hide-unselected");
  ui.hideUnselected.addEventListener("change", () => {
    if (!ui.hideUnselected.checked && !state.termsHaveUnselected && state.data) {
      renderPhaseView(Phase.TERMS, { animate: false });
    }
  });
  bindToggle(ui.showReasons, "show-reasons");
  window.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && state.phase === Phase.GRAPH)
      goTo(Phase.CATEGORIES, { force: true });
  });
  installGestures({
    canvas: ui.canvas,
    getPhase: () => state.phase,
    isLocked: () => state.locked,
    onSwitch: (phase) => goTo(phase, { fromScroll: true }),
  });
}

function readPortalRows() {
  const hash = window.location.hash || "";
  if (!hash.startsWith("#imported=")) return null;
  const raw = hash.slice("#imported=".length);
  try {
    const rows = JSON.parse(decodeURIComponent(raw));
    return Array.isArray(rows) && rows.length ? rows : null;
  } catch {
    return null;
  }
}

async function importPortalRows(rows, { cohort, major }) {
  const url = new URL(window.location.href);
  url.hash = "";
  url.searchParams.set("case", "imported");
  url.searchParams.set("cohort", cohort);
  url.searchParams.set("major", major);
  url.searchParams.delete("cn");
  const catalog = await fetchPlan(url.search);
  if (!catalog.courses?.length) throw new Error(catalog.error || "Could not load the course catalog. Try again.");
  const result = parseStudiedData(rows, catalog.courses);
  if (!result.hasCatalogMatch) {
    throw new Error("No portal courses matched. Check your cohort and specialization, then try again.");
  }
  setCourseHistory(url, result);
  const plan = await fetchPlan(url.search);
  if (!plan.courses?.length) {
    throw new Error(plan.error || "Could not build the imported plan. Check your choices and try again.");
  }
  history.replaceState(null, "", url);
  state.data = plan;
  renderAll();
  const extra = result.failedCount ? ` (${result.failedCount} failed — retake enabled)` : "";
  return `Imported ${result.matchedCount} passed courses from portal${extra}.`;
}

// Solves take ~3s. A draft shown immediately would flash and then be corrected for solves that
// finish quickly (cache hit, in-flight prefetch), so the draft only appears if the solver is slow.
const DRAFT_AFTER_MS = 600;

// ---- hover prefetch --------------------------------------------------------------------------
// Resting the pointer (or focus) on a pin/exclude button warms the plan that click would request,
// so the click often resolves from cache. One prefetch at a time; see api.prefetchPlan.

function excludeChange(card) {
  const id = card.dataset.id;
  const isTermView = Boolean(card.closest("#termGroups")); // the card says where it lives
  const cardTerm = Number(card.dataset.term);
  const token = isTermView && cardTerm > 0 ? `${id}:${cardTerm}` : id;
  const current = currentExcludes();
  if (current.includes(token)) return { pins: currentPins(), excludes: current.filter((t) => t !== token) };
  const pins = { ...currentPins() };
  if (id in pins && (!isTermView || pins[id] === cardTerm)) delete pins[id];
  return { pins, excludes: [...current, token] };
}

function pinChange(card) {
  const id = card.dataset.id;
  const pins = currentPins();
  if (id in pins) {
    delete pins[id];
    return { pins, excludes: currentExcludes() };
  }
  const terms = getValidPinTerms(id, state.data);
  const current = Number(card.dataset.term) || null;
  const target = terms.length === 1 ? terms[0] : terms.length === 0 ? current : null; // a picker decides otherwise
  if (!target) return null;
  return { pins: { ...pins, [id]: target }, excludes: currentExcludes() };
}

function bindPrefetch() {
  let timer = 0;
  const arm = (event) => {
    const button = event.target.closest?.(".pin-btn, .exclude-btn, [data-graph-act]");
    if (!button || state.refreshing || !state.data) return;
    const card = button.closest(".course-card, #graphActions");
    if (!card) return;
    const isPin = button.classList.contains("pin-btn") || button.dataset.graphAct === "pin";
    clearTimeout(timer);
    timer = setTimeout(() => {
      const change = isPin ? pinChange(card) : excludeChange(card);
      if (change) prefetchPlan(preferenceUrl(change.pins, change.excludes).search);
    }, 150);
  };
  const disarm = () => clearTimeout(timer);
  for (const container of [ui.categories, ui.terms, ui.graph]) {
    container.addEventListener("pointerover", arm);
    container.addEventListener("focusin", arm);
    container.addEventListener("pointerout", disarm);
    container.addEventListener("focusout", disarm);
  }
}

async function init() {
  bindControls();
  const fromPortal = window.location.hash.startsWith("#imported=");
  const firstVisit = isFirstVisit() && !fromPortal;
  if (fromPortal) {
    const rows = readPortalRows();
    if (await importer.confirmPortal(rows ? choices => importPortalRows(rows, choices) : null, rows)) return;
    history.replaceState(null, "", window.location.pathname + window.location.search);
  }

  // Show something immediately: the last plan this browser saw (as a draft), or a skeleton.
  const saved = peekLastPlan();
  if (saved) {
    state.data = saved;
    document.body.classList.add("draft");
    renderAll();
  } else {
    showSkeleton(ui.categories);
  }
  solveStatus.start({ expectedMs: typicalSolveMs(), facts: factsFrom(saved), label: "Solving" });

  try {
    state.data = await fetchPlan();
    if (state.data?.summary_text) {
      console.log(state.data.summary_text);
    }
    if (state.data?.error) {
      console.warn(state.data.error);
    }
  } catch (error) {
    solveStatus.finish();
    document.body.classList.remove("draft");
    showBanner(ui.banner, {
      title: saved ? "Could not refresh the plan (showing your last saved plan)" : "Could not load the plan",
      headline: error.message,
    });
    return;
  }
  solveStatus.finish();
  document.body.classList.remove("draft");
  renderAll({ animate: !saved });
  if (firstVisit) importer.open();
}

function renderPhaseView(phase, { animate = true } = {}) {
  const { courses, limits } = state.data;
  const pins = limits?.pinned_courses ?? {};
  const excludes = currentExcludes();
  const visible = !animate;

  if (phase === Phase.CATEGORIES) {
    renderCategoryView(ui.categories, courses, pins, excludes, { visible });
    state.dirty.categories = false;
    if (animate) revealer.watch(ui.categories.querySelectorAll(".course-card"));
  } else if (phase === Phase.TERMS) {
    const includeUnselected = !ui.hideUnselected.checked;
    renderTermView(ui.terms, courses, pins, excludes, {
      includeUnselected,
      visible,
    });
    state.termsHaveUnselected = includeUnselected;
    state.dirty.terms = false;
    if (animate) revealer.watch(ui.terms.querySelectorAll(".course-card"));
  }
}

function renderAll({ animate = true } = {}) {
  const { limits } = state.data;
  ui.count.textContent = summaryText(state.data);
  paramPanel.sync({
    ...limits,
    cohort: state.data.cohort,
    case: state.data.case_id,
    cases: state.data.cases,
  });
  renderStatus();

  state.dirty.categories = true;
  state.dirty.terms = true;
  if (state.phase === Phase.GRAPH) graphView.update(state.data); // keep the open map in step
  else if (state.phase === Phase.CATEGORIES || state.phase === Phase.TERMS) {
    renderPhaseView(state.phase, { animate });
  }
}

// ---- status: banner, pin tray, and exclude tray --------------------------------------------

const currentPins = () => ({ ...(state.data?.limits?.pinned_courses ?? {}) });

function currentExcludes() {
  const limits = state.data?.limits;
  if (!limits?.excluded_courses && !limits?.term_excluded_courses) {
    const url = new URL(window.location.href);
    return (url.searchParams.get("exclude") || "")
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
  }
  const globalEx = limits.excluded_courses ?? [];
  const termExMap = limits.term_excluded_courses ?? {};
  const tokens = [...globalEx];
  for (const [id, terms] of Object.entries(termExMap)) {
    for (const t of terms) {
      tokens.push(`${id}:${t}`);
    }
  }
  return [...new Set(tokens)];
}

/** The solver found nothing to schedule and said why. */
const isFailed = (data) => Boolean(data?.error) && !data.timeline?.length;

/** Pins the returned plan does not keep (the engine may drop one to rescue a plan). */
function unmetPins(data, pins) {
  const termOf = new Map(
    data.courses.map((course) => [course.id, course.term]),
  );
  return Object.keys(pins).filter((id) => termOf.get(id) !== pins[id]);
}

function conflictInfo(data) {
  return (
    data.diagnostics ?? {
      headline: data.error,
      items: [],
      suggestions: [],
      raw: data.error,
    }
  );
}

function renderStatus() {
  const { data } = state;
  const pins = currentPins();
  const excludes = currentExcludes();
  const unmet = new Set(unmetPins(data, pins));
  renderPinTray(ui.pinTray, pins, {
    unmet,
    onUnpin: (id) => {
      const { [id]: _removed, ...rest } = pins;
      applyPreferences({ pins: rest });
    },
    onClear: () => applyPreferences({ pins: {} }),
  });
  renderExcludeTray(ui.excludeTray, excludes, {
    onUnexclude: (token) => {
      applyPreferences({
        excludes: currentExcludes().filter((t) => t !== token),
      });
    },
    onClear: () => applyPreferences({ excludes: [] }),
  });

  if (data.stale) {
    showBanner(ui.banner, {
      title: "Saved plan needs review",
      headline: "Rebuild with current rules before saving this plan.",
      items: data.staleDetails,
      actions: [{ label: "Re-solve with current rules", onClick: () => applyPreferences({ subject: "re-solve plan" }) }],
    });
    return;
  }
  if (!data.error) {
    hideBanner(ui.banner);
    return;
  }
  const info = conflictInfo(data);
  showBanner(ui.banner, {
    title: isFailed(data)
      ? "No plan could be built"
      : unmet.size
        ? `The plan does not keep ${[...unmet].join(", ")} as pinned`
        : "The solver reported a problem",
    headline: info.headline,
    items: info.items,
    hint: info.suggestions?.join(" "),
    raw: info.raw,
    actions: Object.keys(pins).length
      ? [
          {
            label: "Clear all pins",
            onClick: () => applyPreferences({ pins: {} }),
          },
        ]
      : [],
  });
}

// ---- pinning ---------------------------------------------------------------------------------
// Pins live in the URL (`?pin=CSC14003:3,CSC10008:2`), the same parameter the API reads, so
// they survive reloads and can be shared. Any change re-solves the plan.

const pinParam = (pins) =>
  Object.entries(pins)
    .map(([id, term]) => `${id}:${term}`)
    .join(",");

function openAddCourseModal(term) {
  document
    .querySelectorAll(".add-course-modal-backdrop")
    .forEach((el) => el.remove());
  const eligible = getEligibleCoursesForTerm(term, state.data);
  const eligibleById = new Map(eligible.map((c) => [c.id, c]));

  const backdrop = document.createElement("div");
  backdrop.className = "add-course-modal-backdrop";

  const modal = document.createElement("div");
  modal.className = "add-course-modal";

  const header = document.createElement("div");
  header.className = "modal-header";
  header.innerHTML = `
    <div class="modal-title-group">
      <h3>Thêm môn</h3>
      <span class="modal-subtitle">${eligible.length} môn hợp lệ thỏa môn tiên quyết và lịch mở lớp</span>
    </div>
    <button type="button" class="modal-close-btn" aria-label="Đóng">&times;</button>
  `;

  const searchWrap = document.createElement("div");
  searchWrap.className = "modal-search-wrapper";
  searchWrap.innerHTML = `
    <input type="text" class="modal-search-input" placeholder="Tìm kiếm theo mã môn hoặc tên môn..." autocomplete="off">
  `;

  const listContainer = document.createElement("div");
  listContainer.className = "modal-course-list";

  const keyHandler = (e) => {
    if (e.key === "Escape") close();
  };
  const close = () => {
    backdrop.remove();
    document.removeEventListener("keydown", keyHandler);
  };

  function renderList(filter = "") {
    const q = filter.trim().toLowerCase();
    const matched = eligible.filter(
      (c) =>
        !q ||
        c.id.toLowerCase().includes(q) ||
        c.name.toLowerCase().includes(q),
    );

    if (matched.length === 0) {
      listContainer.innerHTML = `
        <div class="modal-empty-hint">
          ${eligible.length === 0 ? "Không có môn học nào có thể thêm vào kỳ này." : "Không tìm thấy môn học phù hợp với từ khóa."}
        </div>
      `;
      return;
    }

    const fragment = document.createDocumentFragment();
    for (const course of matched) {
      const item = document.createElement("div");
      item.className = "modal-course-item";
      item.dataset.id = course.id;
      item.innerHTML = `
        <div class="item-left">
          <span class="item-code">${course.id}</span>
          <span class="item-name">${course.name}</span>
          <span class="item-group">${shortCategory(course.group_id)}</span>
        </div>
        <div class="item-right">
          <span class="item-credits">${course.credits} TC</span>
          <button type="button" class="item-add-btn">＋ Thêm</button>
        </div>
      `;
      fragment.appendChild(item);
    }
    listContainer.replaceChildren(fragment);
  }

  listContainer.addEventListener("click", (e) => {
    const item = e.target.closest(".modal-course-item");
    if (!item) return;
    const course = eligibleById.get(item.dataset.id);
    if (!course) return;

    close();
    const pins = currentPins();
    pins[course.id] = term;

    let optimisticCard = null;
    const grid = ui.terms.querySelector(
      `.term-band[data-term="${term}"] .category-course-grid`,
    );
    if (grid) {
      optimisticCard = createCard(
        { ...course, term, status: "scheduled" },
        { term, pinned: true, showPin: true, visible: true },
      );
      optimisticCard.classList.add("pending");
      const addCard = grid.querySelector(".add-course-card");
      if (addCard) {
        addCard.classList.add("pending");
        grid.insertBefore(optimisticCard, addCard);
      } else {
        grid.append(optimisticCard);
      }
    }

    applyPins(pins, {
      card: optimisticCard,
      optimistic: true,
      subject: `${course.id} in term ${term}`,
    });
  });

  renderList();

  const searchInput = searchWrap.querySelector(".modal-search-input");
  searchInput.addEventListener("input", (e) => renderList(e.target.value));

  modal.appendChild(header);
  modal.appendChild(searchWrap);
  modal.appendChild(listContainer);
  backdrop.appendChild(modal);
  document.body.appendChild(backdrop);

  requestAnimationFrame(() => searchInput.focus());

  document.addEventListener("keydown", keyHandler);
  header.querySelector(".modal-close-btn").addEventListener("click", close);
  backdrop.addEventListener("click", (e) => {
    if (e.target === backdrop) close();
  });
}

function showTermPicker(card, offeredTerms, currentTerm = null) {
  document.querySelectorAll(".term-picker-popover").forEach((p) => p.remove());

  const popover = document.createElement("div");
  popover.className = "term-picker-popover";
  popover.innerHTML = '<div class="term-picker-title">Ghim vào kỳ:</div>';

  const optionsContainer = document.createElement("div");
  optionsContainer.className = "term-picker-options";

  offeredTerms.forEach((term) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "term-picker-btn";
    if (term === currentTerm) {
      btn.classList.add("current");
      btn.textContent = `Kỳ ${term} (hiện tại)`;
    } else {
      btn.textContent = `Kỳ ${term}`;
    }
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      popover.remove();
      togglePin(card, term);
    });
    optionsContainer.appendChild(btn);
  });

  popover.appendChild(optionsContainer);
  card.appendChild(popover);

  const closeHandler = (e) => {
    if (!popover.contains(e.target)) {
      popover.remove();
      document.removeEventListener("click", closeHandler);
    }
  };
  setTimeout(() => document.addEventListener("click", closeHandler), 10);
}

function togglePin(card, targetTerm = null) {
  const id = card.dataset.id;
  const pins = currentPins();
  if (id in pins) {
    delete pins[id];
    return applyPins(pins, { card, subject: id });
  }

  if (targetTerm !== null) {
    pins[id] = Number(targetTerm);
    return applyPins(pins, { card, subject: `${id} in term ${pins[id]}` });
  }

  const validTerms = getValidPinTerms(id, state.data);
  const currentTerm = Number(card.dataset.term) || null;

  if (validTerms.length === 0) {
    if (currentTerm > 0) {
      pins[id] = currentTerm;
      return applyPins(pins, { card, subject: `${id} in term ${pins[id]}` });
    }
    alert(
      "Không tìm thấy kỳ mở lớp hợp lệ thỏa điều kiện tiên quyết cho môn này.",
    );
    return;
  }

  if (validTerms.length === 1) {
    pins[id] = validTerms[0];
    return applyPins(pins, { card, subject: `${id} in term ${pins[id]}` });
  }

  showTermPicker(card, validTerms, currentTerm);
}

function toggleExclude(card) {
  const id = card.dataset.id;
  const isTermView = Boolean(card.closest("#termGroups")); // the card says where it lives
  const cardTerm = Number(card.dataset.term);
  const token = isTermView && cardTerm > 0 ? `${id}:${cardTerm}` : id;

  const current = currentExcludes();
  const pins = currentPins();

  if (current.includes(token)) {
    // Un-exclude
    applyPreferences({
      excludes: current.filter((t) => t !== token),
      card,
      subject: `bỏ cấm ${token}`,
    });
  } else {
    // Exclude: remove matching pins if any
    const nextPins = { ...pins };
    if (id in nextPins && (!isTermView || nextPins[id] === cardTerm)) {
      delete nextPins[id];
    }
    applyPreferences({
      pins: nextPins,
      excludes: [...current, token],
      card,
      subject: `bỏ ${token}`,
    });
  }
}

/** The query a preference change would send, shared by real applies and hover prefetch. */
function preferenceUrl(pins, excludes) {
  const url = new URL(window.location.href);
  if (Object.keys(pins).length) url.searchParams.set("pin", pinParam(pins));
  else url.searchParams.delete("pin");
  if (excludes.length) url.searchParams.set("exclude", excludes.join(","));
  else url.searchParams.delete("exclude");
  return url;
}

/**
 * Re-solve with `pins` and `excludes`. While the solver runs, a locally guessed draft of the
 * result is shown (see guess.js). A newly added pin that the returned plan does not keep is
 * rejected and the previous plan is put back.
 */
async function applyPreferences({
  pins = currentPins(),
  excludes = currentExcludes(),
  card = null,
  optimistic = false,
  subject = "preference change",
} = {}) {
  if (state.refreshing) return;
  const isElement = card instanceof Element;
  const url = preferenceUrl(pins, excludes);
  const prev = state.data;
  const before = currentPins();

  state.refreshing = true;
  if (isElement) card.classList.add("pending");

  // Already prefetched? Then there is nothing to wait for. Otherwise show a draft and the strip.
  let draft = null;
  let draftTimer = 0;
  if (!peekPlan(url.search)) {
    draftTimer = setTimeout(() => {
      draft = guessPlan(prev, { pins, excludes });
      if (draft) {
        state.data = draft;
        document.body.classList.add("draft");
        renderAll({ animate: false });
      }
    }, DRAFT_AFTER_MS);
    solveStatus.start({ expectedMs: typicalSolveMs(), facts: factsFrom(prev), label: "Re-solving" });
  }

  let applied = false;
  try {
    const data = await fetchPlan(url.search);
    clearTimeout(draftTimer);
    if (data?.summary_text) {
      console.log(data.summary_text);
    }
    if (data?.error) {
      console.warn(data.error);
    }
    const added = Object.keys(pins).filter((id) => before[id] !== pins[id]);
    const broken = unmetPins(data, pins).filter((id) => added.includes(id));
    if (broken.length) {
      const info = data.error
        ? conflictInfo(data)
        : {
            headline: "The solver left it out of the plan.",
            items: [],
            suggestions: [],
          };
      state.data = prev;
      document.body.classList.remove("draft");
      if (draft) renderAll({ animate: false });
      showBanner(ui.banner, {
        title: `Couldn't apply ${subject}: the solver could not keep it`,
        headline: info.headline,
        items: info.items,
        hint: info.suggestions?.join(" "),
        raw: info.raw,
        actions: [{ label: "Dismiss", onClick: renderStatus }],
      });
      solveStatus.finish();
      return;
    }
    // Mark where the draft guessed wrong so the real answer can flag those cards briefly.
    if (draft) {
      const changed = diffTerms(draft, data);
      for (const course of data.courses) course.settled = changed.has(course.id);
      solveStatus.finish({
        note: changed.size ? `Solver adjusted ${changed.size} course${changed.size > 1 ? "s" : ""}` : "Solver confirmed the draft",
      });
    } else {
      for (const course of data.courses) course.settled = false;
      solveStatus.finish();
    }
    state.data = data;
    document.body.classList.remove("draft");
    history.replaceState(null, "", url);
    renderAll({ animate: false });
    applied = true;
  } catch (error) {
    clearTimeout(draftTimer);
    state.data = prev;
    document.body.classList.remove("draft");
    if (draft) renderAll({ animate: false });
    solveStatus.finish();
    showBanner(ui.banner, {
      title: "Could not update the plan",
      headline: error.message,
      actions: [{ label: "Dismiss", onClick: renderStatus }],
    });
  } finally {
    if (isElement) {
      if (optimistic && !applied) {
        card.remove();
        ui.terms
          .querySelectorAll(".add-course-card.pending")
          .forEach((el) => el.classList.remove("pending"));
      } else {
        card.classList.remove("pending");
      }
    }
    state.refreshing = false;
  }
}

function applyPins(next, opts = {}) {
  return applyPreferences({ pins: next, ...opts });
}

init();
