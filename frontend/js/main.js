// Page controller: owns the single `phase` and every transition between phases.
import { fetchPlan } from "./api.js";
import { renderCategoryView, renderTermView } from "./cards.js";
import { Phase, PHASE_HINTS, REDUCED_MOTION } from "./config.js";
import { $ } from "./dom.js";
import { installGestures } from "./gestures.js";
import { GraphView } from "./graph/view.js";
import { getValidPinTerms, summaryText } from "./model.js";
import { Revealer } from "./reveal.js";
import { hideBanner, renderPinTray, showBanner } from "./status.js";

const ui = {
  canvas: $("#courseCanvas"),
  categories: $("#categoryGroups"),
  terms: $("#termGroups"),
  graph: $("#graphGroups"),
  hint: $("#phaseHint"),
  count: $("#courseCount"),
  banner: $("#statusBanner"),
  pinTray: $("#pinTray"),
  viewBtn: $("#viewBtn"),
  graphBtn: $("#graphBtn"),
  hideUnselected: $("#hideUnselected"),
  showReasons: $("#showReasons"),
};

const state = {
  data: null,
  phase: Phase.CATEGORIES,
  locked: false,   // true while a transition is settling; gestures are ignored
  refreshing: false, // a pin change is re-solving
  transition: 0,   // id of the latest transition, so a stale one cannot unlock a newer one
};

const revealer = new Revealer();
const graphView = new GraphView(ui.graph, { onBack: () => goTo(Phase.CATEGORIES, { force: true }) });

function playFlash() {
  if (REDUCED_MOTION) return;
  const flash = document.createElement("div");
  flash.className = "phase-flash";
  document.body.appendChild(flash);
  flash.addEventListener("animationend", () => flash.remove());
}

function goTo(next, { force = false } = {}) {
  if (next === state.phase || (state.locked && !force)) return;

  const id = ++state.transition;
  const unlock = () => { if (id === state.transition) state.locked = false; };
  state.locked = true;
  playFlash();

  if (state.phase === Phase.GRAPH) graphView.close();
  state.phase = next;
  document.body.dataset.phase = next;
  ui.hint.textContent = PHASE_HINTS[next];
  ui.viewBtn.textContent = next === Phase.TERMS ? "By category" : "By term";

  switch (next) {
    case Phase.GRAPH:
      window.scrollTo({ top: 0, behavior: "instant" });
      graphView.open(state.data).then(unlock);
      break;
    case Phase.TERMS:
      revealer.replay(ui.terms);
      // land at the bottom so scrolling up walks back through the timeline
      window.scrollTo({ top: document.documentElement.scrollHeight - window.innerHeight, behavior: "instant" });
      requestAnimationFrame(unlock);
      break;
    default:
      window.scrollTo({ top: 0, behavior: "instant" });
      requestAnimationFrame(unlock);
  }
}

function bindControls() {
  ui.graphBtn.addEventListener("click", () => goTo(Phase.GRAPH));
  ui.viewBtn.addEventListener("click", () => goTo(state.phase === Phase.TERMS ? Phase.CATEGORIES : Phase.TERMS));
  for (const container of [ui.categories, ui.terms]) {
    container.addEventListener("click", (event) => {
      const button = event.target.closest(".pin-btn");
      if (button) togglePin(button.closest(".course-card"));
    });
  }
  // The checkbox is the single source of truth: body classes are always derived from it.
  const bindToggle = (input, className) => {
    const sync = () => document.body.classList.toggle(className, input.checked);
    input.addEventListener("change", sync);
    sync(); // apply the initial state, whatever the browser restored
  };
  bindToggle(ui.hideUnselected, "hide-unselected");
  bindToggle(ui.showReasons, "show-reasons");
  window.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && state.phase === Phase.GRAPH) goTo(Phase.CATEGORIES, { force: true });
  });
  installGestures({
    canvas: ui.canvas,
    getPhase: () => state.phase,
    isLocked: () => state.locked,
    onSwitch: goTo,
  });
}

async function init() {
  bindControls();
  try {
    state.data = await fetchPlan();
    if (state.data?.summary_text) {
      console.log(state.data.summary_text);
    }
    if (state.data?.error) {
      console.warn(state.data.error);
    }
  } catch (error) {
    showBanner(ui.banner, { title: "Could not load the plan", headline: error.message });
    return;
  }
  renderAll();
}

function renderAll() {
  const { courses, limits } = state.data;
  const pins = limits?.pinned_courses ?? {};
  ui.count.textContent = summaryText(state.data);
  renderStatus();

  renderCategoryView(ui.categories, courses, pins);
  renderTermView(ui.terms, courses, pins);
  revealer.watch(ui.categories.querySelectorAll(".course-card"));
  revealer.watch(ui.terms.querySelectorAll(".course-card"));
}

// ---- status: banner and pin tray -----------------------------------------------------------

const currentPins = () => ({ ...(state.data?.limits?.pinned_courses ?? {}) });

/** The solver found nothing to schedule and said why. */
const isFailed = (data) => Boolean(data?.error) && !data.timeline?.length;

/** Pins the returned plan does not keep (the engine may drop one to rescue a plan). */
function unmetPins(data, pins) {
  const termOf = new Map(data.courses.map((course) => [course.id, course.term]));
  return Object.keys(pins).filter((id) => termOf.get(id) !== pins[id]);
}

function conflictInfo(data) {
  return data.diagnostics ?? { headline: data.error, items: [], suggestions: [], raw: data.error };
}

function renderStatus() {
  const { data } = state;
  const pins = currentPins();
  const unmet = new Set(unmetPins(data, pins));
  renderPinTray(ui.pinTray, pins, {
    unmet,
    onUnpin: (id) => {
      const { [id]: _removed, ...rest } = pins;
      applyPins(rest);
    },
    onClear: () => applyPins({}),
  });

  if (!data.error) {
    hideBanner(ui.banner);
    return;
  }
  const info = conflictInfo(data);
  showBanner(ui.banner, {
    title: isFailed(data)
      ? "No plan could be built"
      : unmet.size ? `The plan does not keep ${[...unmet].join(", ")} as pinned` : "The solver reported a problem",
    headline: info.headline,
    items: info.items,
    hint: info.suggestions?.join(" "),
    raw: info.raw,
    actions: Object.keys(pins).length ? [{ label: "Clear all pins", onClick: () => applyPins({}) }] : [],
  });
}

// ---- pinning ---------------------------------------------------------------------------------
// Pins live in the URL (`?pin=CSC14003:3,CSC10008:2`), the same parameter the API reads, so
// they survive reloads and can be shared. Any change re-solves the plan.

const pinParam = (pins) => Object.entries(pins).map(([id, term]) => `${id}:${term}`).join(",");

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
    alert("Không tìm thấy kỳ mở lớp hợp lệ thỏa điều kiện tiên quyết cho môn này.");
    return;
  }

  if (validTerms.length === 1) {
    pins[id] = validTerms[0];
    return applyPins(pins, { card, subject: `${id} in term ${pins[id]}` });
  }

  showTermPicker(card, validTerms, currentTerm);
}

/**
 * Re-solve with `next` pins. A newly added pin that the returned plan does not keep (no plan at
 * all, or the engine dropped it to rescue one) is rejected and the old plan stays on screen, so
 * a click can never strand the user. Removing pins is always accepted, which lets a link with
 * several bad pins be cleaned up one at a time.
 */
async function applyPins(next, { card = null, subject = "that pin" } = {}) {
  if (state.refreshing) return;
  const url = new URL(window.location.href);
  if (Object.keys(next).length) url.searchParams.set("pin", pinParam(next));
  else url.searchParams.delete("pin");

  state.refreshing = true;
  card?.classList.add("pending");
  try {
    const data = await fetchPlan(url.search);
    if (data?.summary_text) {
      console.log(data.summary_text);
    }
    if (data?.error) {
      console.warn(data.error);
    }
    const before = currentPins();
    const added = Object.keys(next).filter((id) => before[id] !== next[id]);
    const broken = unmetPins(data, next).filter((id) => added.includes(id));
    if (broken.length) {
      const info = data.error ? conflictInfo(data) : { headline: "The solver left it out of the plan.", items: [], suggestions: [] };
      showBanner(ui.banner, {
        title: `Couldn't pin ${subject}: the solver could not keep it`,
        headline: info.headline,
        items: info.items,
        hint: info.suggestions?.join(" "),
        raw: info.raw,
        actions: [{ label: "Dismiss", onClick: renderStatus }],
      });
      card?.classList.remove("pending");
      return;
    }
    state.data = data;
    history.replaceState(null, "", url);
    renderAll();
  } catch (error) {
    showBanner(ui.banner, {
      title: "Could not update the plan",
      headline: error.message,
      actions: [{ label: "Dismiss", onClick: renderStatus }],
    });
    card?.classList.remove("pending");
  } finally {
    state.refreshing = false;
  }
}

init();
