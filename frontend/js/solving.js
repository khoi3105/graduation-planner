// Keeps people busy while the solver runs: a progress strip with an ETA, rotating plan facts drawn
// from the data already on screen, and skeleton cards when there is nothing to show yet.
// The phase lines are narration, not real solver telemetry.
import { REDUCED_MOTION } from "./config.js";
import { el } from "./dom.js";

const PHASES = [
  "Reading prerequisites",
  "Checking which terms each course is offered",
  "Balancing credit load across terms",
  "Looking for a shorter path to graduation",
  "Verifying the plan",
];
const SHOW_AFTER_MS = 150; // a cache hit should never flash the strip
const FACT_EVERY_MS = 2600;

/** Short, true observations about the plan on screen. */
export function factsFrom(data) {
  const facts = [];
  const open = (data?.courses ?? []).filter((c) => !c.passed);
  const critical = open.filter((c) => c.critical);
  if (critical.length) facts.push(`${critical.length} courses sit on the critical path: a slip in any of them delays the finish.`);
  const top = [...open].sort((a, b) => (b.unlock ?? 0) - (a.unlock ?? 0))[0];
  if (top?.unlock > 1) facts.push(`${top.id} unlocks ${top.unlock} later courses, so it is worth taking early.`);
  const scheduled = open.filter((c) => c.term);
  const terms = new Set(scheduled.map((c) => c.term)).size;
  if (scheduled.length && terms) {
    const credits = scheduled.reduce((sum, c) => sum + (c.credits || 0), 0);
    facts.push(`${scheduled.length} courses over ${terms} terms is about ${Math.round(credits / terms)} credits a term.`);
  }
  const flexible = open.filter((c) => c.slack > 1).length;
  if (flexible) facts.push(`${flexible} courses have room to move without delaying graduation.`);
  facts.push("Tip: hover a pin or exclude button and the next plan is often ready before you click.");
  return facts;
}

export function showSkeleton(container, count = 12) {
  const cards = Array.from({ length: count }, () =>
    el("article", { class: "course-card skeleton visible" }, [
      el("span", { class: "sk-line short" }), el("span", { class: "sk-line" }), el("span", { class: "sk-line" }),
    ]));
  container.replaceChildren(el("section", { class: "category-band" }, [
    el("div", { class: "category-course-grid" }, cards),
  ]));
}

export function createSolveStatus(strip) {
  const bar = el("span", { class: "solve-bar" });
  const phase = el("strong", { class: "solve-phase" });
  const fact = el("span", { class: "solve-fact" });
  const clock = el("span", { class: "solve-clock" });
  strip.replaceChildren(el("div", { class: "solve-track" }, [bar]), phase, clock, fact);
  strip.setAttribute("role", "status");

  let timers = [];
  let session = 0;

  const clear = () => { timers.forEach((t) => { clearTimeout(t); clearInterval(t); }); timers = []; };

  function start({ expectedMs = null, facts = [], label = "Solving" } = {}) {
    clear();
    const id = ++session;
    const t0 = performance.now();
    const expected = Math.max(expectedMs ?? 3000, 800);
    let factIndex = 0;
    const lines = facts.length ? facts : ["Working through every term the courses can be offered in."];

    timers.push(setTimeout(() => {
      if (id !== session) return;
      strip.hidden = false;
      document.body.classList.add("solving");
      fact.textContent = lines[0];
    }, SHOW_AFTER_MS));

    timers.push(setInterval(() => {
      if (id !== session) return;
      const t = performance.now() - t0;
      const progress = 1 - Math.exp(-t / (expected * 0.55)); // eases toward 1, never reaches it
      bar.style.transform = `scaleX(${(progress * 0.94).toFixed(3)})`;
      phase.textContent = `${label}: ${PHASES[Math.min(PHASES.length - 1, Math.floor(progress * PHASES.length))]}…`;
      clock.textContent = t > expected * 1.2 ? `${(t / 1000).toFixed(0)}s, still going` : `${(t / 1000).toFixed(1)}s`;
    }, 100));

    timers.push(setInterval(() => {
      if (id !== session) return;
      factIndex = (factIndex + 1) % lines.length;
      if (!REDUCED_MOTION) { fact.classList.remove("swap"); void fact.offsetWidth; fact.classList.add("swap"); }
      fact.textContent = lines[factIndex];
    }, FACT_EVERY_MS));
  }

  /** `note` is shown briefly, e.g. "Solver adjusted 3 courses". */
  function finish({ note = "" } = {}) {
    session += 1;
    clear();
    document.body.classList.remove("solving");
    if (strip.hidden) return;
    bar.style.transform = "scaleX(1)";
    phase.textContent = note || "Done";
    clock.textContent = "";
    timers.push(setTimeout(() => { strip.hidden = true; }, note ? 1800 : 350));
  }

  return { start, finish };
}
