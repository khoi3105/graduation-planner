// Keeps people busy while the solver runs: a progress strip with an ETA, rotating plan facts drawn
// from the data already on screen, and skeleton cards when there is nothing to show yet.
// The phase lines are narration, not real solver telemetry.
import { REDUCED_MOTION } from "./config.js";
import { el } from "./dom.js";

// Solves take about 3s, so three phases (about a second each) read calmly; five would flicker.
const PHASES = [
  "Reading prerequisites and offered terms",
  "Balancing credit load across terms",
  "Verifying the plan",
];
const SHOW_AFTER_MS = 150; // a cache hit should never flash the strip
const FACT_EVERY_MS = 3500; // a normal solve shows one fact; only slow ones rotate
const LINGER_MS = 10000; // a result note drains from full to empty over this long, then goes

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
  let lingering = false; // a result note is showing and can be dismissed by a click

  const clear = () => { timers.forEach((t) => { clearTimeout(t); clearInterval(t); }); timers = []; };

  function hide() {
    clear();
    lingering = false;
    strip.classList.remove("lingering");
    strip.removeAttribute("title");
    strip.hidden = true;
    bar.style.transition = "";
  }

  strip.addEventListener("click", () => { if (lingering) hide(); });

  function start({ expectedMs = null, facts = [], label = "Solving" } = {}) {
    clear();
    lingering = false;
    strip.classList.remove("lingering");
    strip.removeAttribute("title");
    bar.style.transition = ""; // back to the stylesheet's quick fill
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
    bar.style.transition = "";
    bar.style.transform = "scaleX(1)";
    phase.textContent = note || "Done";
    clock.textContent = "";
    if (!note) {
      timers.push(setTimeout(hide, 350));
      return;
    }
    // A note stays for LINGER_MS with the bar draining from full to empty, or until it is clicked.
    lingering = true;
    strip.classList.add("lingering");
    strip.title = "Click to dismiss";
    void bar.offsetWidth; // commit the full bar before animating it down
    if (!REDUCED_MOTION) {
      bar.style.transition = `transform ${LINGER_MS}ms linear`;
      bar.style.transform = "scaleX(0)";
    }
    timers.push(setTimeout(hide, LINGER_MS));
  }

  return { start, finish };
}
