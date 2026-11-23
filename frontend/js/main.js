// Page controller: owns the single `phase` and every transition between phases.
import { fetchPlan } from "./api.js";
import { renderCategoryView, renderTermView } from "./cards.js";
import { Phase, PHASE_HINTS, REDUCED_MOTION } from "./config.js";
import { $ } from "./dom.js";
import { installGestures } from "./gestures.js";
import { GraphView } from "./graph/view.js";
import { summaryText } from "./model.js";
import { Revealer } from "./reveal.js";

const ui = {
  canvas: $("#courseCanvas"),
  categories: $("#categoryGroups"),
  terms: $("#termGroups"),
  graph: $("#graphGroups"),
  hint: $("#phaseHint"),
  count: $("#courseCount"),
  banner: $("#statusBanner"),
  viewBtn: $("#viewBtn"),
  graphBtn: $("#graphBtn"),
  hideUnavailable: $("#hideUnavailable"),
};

const state = {
  data: null,
  phase: Phase.CATEGORIES,
  locked: false,   // true while a transition is settling; gestures are ignored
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

function showError(message) {
  ui.banner.textContent = message;
  ui.banner.hidden = false;
}

function bindControls() {
  ui.graphBtn.addEventListener("click", () => goTo(Phase.GRAPH));
  ui.viewBtn.addEventListener("click", () => goTo(state.phase === Phase.TERMS ? Phase.CATEGORIES : Phase.TERMS));
  ui.hideUnavailable.addEventListener("change", (event) => {
    document.body.classList.toggle("hide-unavailable", event.target.checked);
  });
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
  } catch (error) {
    showError(error.message);
    return;
  }

  const { courses, error } = state.data;
  ui.count.textContent = summaryText(state.data);
  if (error) showError(error);

  renderCategoryView(ui.categories, courses);
  renderTermView(ui.terms, courses);
  revealer.watch(ui.categories.querySelectorAll(".course-card"));
  revealer.watch(ui.terms.querySelectorAll(".course-card"));
}

init();
