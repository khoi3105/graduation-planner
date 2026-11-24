const $ = (selector) => document.querySelector(selector);

let data = null;
let revealObserver = null;
let termPhase = false;
let lastY = 0;
let switching = false; // ignore scroll events caused by the switch itself

async function loadData() {
  const query = new URLSearchParams(window.location.search);
  const params = new URLSearchParams();
  for (const [key, value] of query.entries()) {
    params.append(key, value);
  }
  if (!params.has("case")) params.set("case", "2");
  if (!params.has("program")) params.set("program", "clc");

  const response = await fetch(`/api/run?${params.toString()}`);
  data = await response.json();

  if (data.summary_text) {
    console.log(data.summary_text);
  }
  if (data.error) {
    console.warn(data.error);
  }

  renderCategories();
  setupRevealAnimation();
  setupTermPhase();
  setupGraphPhase();
}

function renderCategories() {
  const meta = [];
  if (data.case_name) meta.push(data.case_name);
  if (data.limits?.major) meta.push(data.limits.major.toUpperCase());
  if (data.limits?.max_credits) meta.push(`Max ${data.limits.max_credits} TC`);
  if (data.limits?.fast_track) meta.push("Fast-track");
  const metaStr = meta.length ? ` · ${meta.join(" | ")}` : "";
  $("#courseCount").textContent = `${data.courses.length} courses${metaStr}`;
  const groups = new Map();

  data.courses.forEach((course) => {
    const key = course.group_id || "Other";
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(course);
  });

  const container = $("#categoryGroups");
  container.innerHTML = "";

  [...groups.entries()]
    .sort(([a], [b]) => a.localeCompare(b))
    .forEach(([groupId, courses]) => {
      const band = document.createElement("section");
      band.className = "category-band";
      band.dataset.group = groupId;

      band.innerHTML = `
        <h2 class="category-title">${escapeHtml(shortCategory(groupId))}</h2>
        <div class="category-course-grid">
          ${courses.map(renderCourseCard).join("")}
        </div>`;
      container.appendChild(band);
    });
}

function renderCourseCard(course) {
  return `
    <article class="course-card ${course.passed ? "passed" : course.term ? "scheduled" : "unavailable"} ${course.slack === 0 ? "critical" : ""}"
             data-id="${escapeHtml(course.id)}"
             data-original="true"
             data-term="${course.term || ""}">
      <span class="code">${escapeHtml(course.id)}</span>
      <h3>${escapeHtml(course.name)}</h3>
      <div class="course-meta">
        <strong>${course.credits} TC</strong>
      </div>
    </article>`;
}

function shortCategory(groupId) {
  const labels = {
    "DAI_CUONG": "DAI CUONG",
    "CO_SO_NGANH": "CO SO NGANH",
    "CHUYEN_NGANH": "CHUYEN NGANH",
    "TỰ_CHỌN": "TU CHON",
  };
  return labels[groupId] || groupId.replaceAll("_", " ");
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function setupRevealAnimation() {
  revealObserver?.disconnect();
  revealObserver = new IntersectionObserver((entries) => {
    entries.forEach((entry) => {
      if (entry.isIntersecting) {
        entry.target.classList.add("visible");
        revealObserver.unobserve(entry.target);
      }
    });
  }, {
    threshold: 0.08,
    rootMargin: "0px 0px -8% 0px",
  });

  document.querySelectorAll(".course-card").forEach((card, index) => {
    card.style.transitionDelay = `${Math.min(index % 8, 7) * 45}ms`;
    revealObserver.observe(card);
  });
}

function setupTermPhase() {
  const container = $("#termGroups");
  container.innerHTML = "";

  // Show only terms used by scheduled or passed courses. Offerings and unavailable
  // courses do not create empty timeline bands.
  const usedTerms = new Set();
  data.courses.forEach((course) => {
    if (course.term) {
      usedTerms.add(course.term);
    }
  });

  const terms = [...usedTerms];
  terms.sort((a, b) => (b || Infinity) - (a || Infinity));
  terms.forEach((term) => {
    const band = document.createElement("section");
    band.className = "category-band term-band"; // same look as category bands
    band.dataset.term = term;
    band.innerHTML = `
      <h2 class="category-title">${term ? "TERM " + term : "UNAVAILABLE"}</h2>
      <div class="category-course-grid"></div>`;
    container.appendChild(band);
  });

  lastY = window.scrollY;
  window.addEventListener("wheel", onWheel, { passive: true });
  window.addEventListener("touchstart", onTouchStart, { passive: true });
  window.addEventListener("touchmove", onTouchMove, { passive: true });
  window.addEventListener("touchend", onTouchEnd, { passive: true });
}

const PULL_THRESHOLD = 700; // wheel/touch distance needed to break through
let pull = 0;
let pullTimer = null;
let touchStartY = null;

function atEdge(direction) {
  const max = document.documentElement.scrollHeight - window.innerHeight;
  // direction -1: pulling up at top of categories; +1: pushing down at bottom of terms
  return termPhase ? direction > 0 && window.scrollY >= max - 2 : direction < 0 && window.scrollY <= 0;
}


function renderPull() {
  const ratio = Math.min(pull / PULL_THRESHOLD, 1);
  const offset = Math.min(ratio, 1) * 140 * (termPhase ? -1 : 1);
  const canvas = document.querySelector(".course-canvas");
  canvas.style.transition = pull > 0 ? "none" : "transform .45s cubic-bezier(.2,.8,.2,1)";
  canvas.style.transform = pull > 0 ? `translateY(${offset}px) scale(${1 - ratio * 0.04})` : "";
}

function resetPull() {
  pull = 0;
  renderPull();
}

function addPull(amount) {
  if (switching) return;
  pull += amount;
  renderPull();
  if (pull >= PULL_THRESHOLD) {
    pull = 0;
    flashTransition();
    renderPull();
    setPhase(!termPhase);
  }
}

function flashTransition() {
  if (REDUCED_MOTION) return;
  const flash = document.createElement("div");
  flash.className = "phase-flash";
  document.body.appendChild(flash);
  flash.addEventListener("animationend", () => flash.remove());
}

function onWheel(event) {
  if (Math.abs(event.deltaX) > Math.abs(event.deltaY)) {
    handleHorizontalWheel(event);
    return;
  }
  if (graphPhase) return;
  const direction = Math.sign(event.deltaY);
  if (direction !== 0 && atEdge(direction)) {
    addPull(Math.abs(event.deltaY));
    clearTimeout(pullTimer);
    pullTimer = setTimeout(resetPull, 350); // let go -> snap back
  } else if (pull > 0) {
    resetPull();
  }
}

function onTouchStart(event) {
  touchStartY = event.touches[0].clientY;
  hStartX = event.touches[0].clientX;
}

function onTouchMove(event) {
  if (hStartX !== null) {
    const dx = hStartX - event.touches[0].clientX; // >0 finger moving left = scroll right
    const dy = (touchStartY ?? 0) - event.touches[0].clientY;
    if (Math.abs(dx) > Math.abs(dy) && Math.abs(dx) > 10) {
      dragHorizontal(dx);
      return;
    }
  }
  if (graphPhase) return;
  if (touchStartY === null) return;
  const dy = event.touches[0].clientY - touchStartY; // >0 finger moving down = scroll up
  const direction = dy > 0 ? -1 : 1;
  if (atEdge(direction)) {
    pull = Math.abs(dy) * 2.5;
    renderPull();
    if (pull >= PULL_THRESHOLD) {
      touchStartY = null;
      pull = 0;
      flashTransition();
      renderPull();
      setPhase(!termPhase);
    }
  } else if (pull > 0) {
    resetPull();
  }
}

function onTouchEnd() {
  touchStartY = null;
  hStartX = null;
  resetPull();
  resetHPull();
}

// ---- Dependency graph view: pull / drag to the right ----
let graphPhase = false;
let hpull = 0;
let hTimer = null;
let hStartX = null;

function graphScroller() {
  return $("#graphGroups");
}

function renderHPull() {
  const ratio = Math.min(hpull / PULL_THRESHOLD, 1);
  const canvas = document.querySelector(".course-canvas");
  canvas.style.transition = hpull > 0 ? "none" : "transform .45s cubic-bezier(.2,.8,.2,1)";
  const offset = ratio * 140 * (graphPhase ? 1 : -1);
  canvas.style.transform = hpull > 0 ? `translateX(${offset}px) scale(${1 - ratio * 0.04})` : "";
}

function resetHPull() {
  hpull = 0;
  renderHPull();
}

function commitHPull() {
  hpull = 0;
  hStartX = null;
  flashTransition();
  renderHPull();
  if (graphPhase) setPhase(false); else setGraphPhase();
}

function horizontalAtEdge(sign) {
  // sign > 0: moving right (to graph); sign < 0: moving left at left edge of graph
  return graphPhase ? false : sign > 0;
}

function handleHorizontalWheel(event) {
  if (switching) return;
  const sign = Math.sign(event.deltaX);
  if (sign !== 0 && horizontalAtEdge(sign)) {
    hpull += Math.abs(event.deltaX);
    renderHPull();
    clearTimeout(hTimer);
    hTimer = setTimeout(resetHPull, 350);
    if (hpull >= PULL_THRESHOLD) commitHPull();
  } else if (hpull > 0) {
    resetHPull();
  }
}

function dragHorizontal(dx) {
  if (switching) return;
  // dx > 0: dragged left (scroll right)
  if (horizontalAtEdge(dx > 0 ? 1 : -1)) {
    hpull = Math.abs(dx) * 2.5;
    renderHPull();
    if (hpull >= PULL_THRESHOLD) commitHPull();
  } else if (hpull > 0) {
    resetHPull();
  }
}

function setupGraphPhase() {
  const canvas = $("#courseCanvas");
  const graph = document.createElement("div");
  graph.id = "graphGroups";
  graph.setAttribute("aria-hidden", "true");
  canvas.appendChild(graph);

  window.addEventListener("mousedown", (event) => {
    if (event.button === 0) hStartX = event.clientX;
  });
  window.addEventListener("mousemove", (event) => {
    if (hStartX === null || !(event.buttons && 1)) return;
    const dx = hStartX - event.clientX;
    if (Math.abs(dx) > 10) dragHorizontal(dx);
  });
  window.addEventListener("mouseup", () => {
    hStartX = null;
    resetHPull();
  });
}

function depthMap() {
  const prereqs = new Map(data.courses.map((c) => [c.id, []]));
  data.edges.forEach((e) => {
    if (prereqs.has(e.target) && prereqs.has(e.source)) prereqs.get(e.target).push(e.source);
  });
  const memo = new Map();
  const visiting = new Set();
  const depth = (id) => {
    if (memo.has(id)) return memo.get(id);
    if (visiting.has(id)) return 0;
    visiting.add(id);
    const d = prereqs.get(id).reduce((m, p) => Math.max(m, depth(p) + 1), 0);
    visiting.delete(id);
    memo.set(id, d);
    return d;
  };
  data.courses.forEach((c) => depth(c.id));
  return memo;
}

let cy = null;
const GROUP_COLORS = ["#3157d5", "#20a86b", "#f0a43a", "#d54a7a", "#8a56d6", "#2aa1b8", "#7a8a2e", "#c4572b"];
const STATUS_COLORS = {
  passed: "#20a86b",
  scheduled: "#3157d5",
  unavailable: "#abb5ca",
  critical: "#f0a43a",
};

function statusColorOf(course) {
  if (course.passed) return STATUS_COLORS.passed;
  return course.term ? STATUS_COLORS.scheduled : STATUS_COLORS.unavailable;
}

const REDUCED_MOTION = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
let moveTimer = null;
let moving = false;

// Edges are resolved dynamically: cheap straight lines while the map moves, full curves
// with arrows once it settles, and only edges that touch the viewport are drawn at all.
function cullEdges(edges) {
  const ext = cy.extent();
  const focused = cy.elements(".hl").length > 0;
  const lod = cy.zoom() < 0.3 && !focused; // far away: drop edges, keep the overview calm
  cy.batch(() => {
    edges.forEach((edge) => {
      if (edge.hasClass("hl")) { edge.removeClass("cull"); return; }
      const a = edge.source().position();
      const b = edge.target().position();
      const visible = Math.max(a.x, b.x) + 110 >= ext.x1 && Math.min(a.x, b.x) - 110 <= ext.x2 &&
        Math.max(a.y, b.y) + 32 >= ext.y1 && Math.min(a.y, b.y) - 32 <= ext.y2;
      const cull = !visible || lod;
      if (edge.hasClass("cull") !== cull) edge.toggleClass("cull", cull); // skip no-op style invalidation
    });
  });
}

function updateMap() {
  if (!cy) return;
  cy.batch(() => {
    cullEdges(cy.edges());
    cy.edges(".moving").removeClass("moving");
  });
  moving = false;
  const zoom = cy.zoom();
  const readout = document.querySelector("#mapZoom");
  if (readout) readout.textContent = Math.round(zoom * 100) + "%";
  const host = document.querySelector("#cyHost");
  if (host) {
    const p = cy.pan();
    host.style.backgroundSize = `${48 * zoom}px ${48 * zoom}px`;
    host.style.backgroundPosition = `${p.x}px ${p.y}px`;
  }
}

function onMapMove() {
  keepMapVisible();
  const host = document.querySelector("#cyHost");
  if (host && cy) {
    const p = cy.pan();
    const z = cy.zoom();
    host.style.backgroundSize = `${48 * z}px ${48 * z}px`;
    host.style.backgroundPosition = `${p.x}px ${p.y}px`;
  }
  if (!moving) {
    moving = true;
    // Straight-line mode is only for free panning. During an animated glide to a node, or while
    // a focus is active, swapping every edge's shape is itself a visible snap.
    if (!cy.animated() && !cy.elements(".hl").length) cy.batch(() => cy.edges().not(".cull").addClass("moving"));
  }
  clearTimeout(moveTimer);
  moveTimer = setTimeout(updateMap, 160);
}

function focusNode(node) {
  cy.stop(); // drop any running glide; cytoscape would otherwise queue the new one behind it
  const target = { zoom: Math.max(cy.zoom(), 0.6), position: node.position() };
  if (REDUCED_MOTION) cy.viewport({ zoom: target.zoom, pan: { x: cy.width() / 2 - target.position.x * target.zoom, y: cy.height() / 2 - target.position.y * target.zoom } });
  else cy.animate({ zoom: target.zoom, center: { eles: node } }, { duration: 450, easing: "ease-out-cubic" });
}

let clampingMapPan = false;

function keepMapVisible() {
  if (!cy || clampingMapPan) return;
  const bounds = cy.elements().renderedBoundingBox();
  if (![bounds.x1, bounds.y1, bounds.x2, bounds.y2].every(Number.isFinite)) return;
  const margin = 80;
  let dx = 0;
  let dy = 0;

  if (bounds.x2 < margin) dx = margin - bounds.x2;
  else if (bounds.x1 > cy.width() - margin) dx = cy.width() - margin - bounds.x1;
  if (bounds.y2 < margin) dy = margin - bounds.y2;
  else if (bounds.y1 > cy.height() - margin) dy = cy.height() - margin - bounds.y1;

  if (!dx && !dy) return;
  clampingMapPan = true;
  const pan = cy.pan();
  cy.pan({ x: pan.x + dx, y: pan.y + dy });
  clampingMapPan = false;
}

function zoomBy(factor) {
  cy.stop();
  const zoom = Math.min(cy.maxZoom(), Math.max(cy.minZoom(), cy.zoom() * factor));
  const opts = { zoom, renderedPosition: { x: cy.width() / 2, y: cy.height() / 2 } };
  if (REDUCED_MOTION) cy.zoom(opts); else cy.animate({ ...opts }, { duration: 300, easing: "ease-out-cubic" });
}

function setupMapBehaviour(graph) {
  const hud = document.createElement("div");
  hud.id = "mapHud";
  hud.innerHTML = '<button type="button" data-z="1.3" aria-label="Zoom in">+</button>' +
    '<span id="mapZoom"></span>' +
    '<button type="button" data-z="0.77" aria-label="Zoom out">&minus;</button>' +
    '<button type="button" data-fit="1" aria-label="Fit all">&#9974;</button>';
  graph.appendChild(hud);
  hud.addEventListener("click", (event) => {
    const btn = event.target.closest("button");
    if (!btn) return;
    if (btn.dataset.fit) {
      cy.stop();
      if (REDUCED_MOTION) cy.fit(undefined, 40); else cy.animate({ fit: { eles: cy.elements(), padding: 40 } }, { duration: 450, easing: "ease-out-cubic" });
    } else zoomBy(parseFloat(btn.dataset.z));
  });
  // Two-finger trackpad scroll pans the map; pinch (ctrl+wheel) and a classic mouse wheel zoom.
  // Trackpads fire wheel events faster than the screen refreshes; applying each one forces a
  // redraw per event. Accumulate them and apply once per frame instead.
  let wheelRaf = 0, panX = 0, panY = 0, zoomF = 1, zoomAt = null;
  const flushWheel = () => {
    wheelRaf = 0;
    if (!cy) { panX = panY = 0; zoomF = 1; zoomAt = null; return; }
    if (cy.animated()) cy.stop(); // user input wins over a running glide
    if (zoomAt) {
      const zoom = Math.min(cy.maxZoom(), Math.max(cy.minZoom(), cy.zoom() * zoomF));
      cy.zoom({ level: zoom, renderedPosition: zoomAt });
    }
    if (panX || panY) cy.panBy({ x: panX, y: panY });
    panX = panY = 0; zoomF = 1; zoomAt = null;
  };
  graph.addEventListener("wheel", (event) => {
    if (!cy) return;
    event.preventDefault();
    event.stopPropagation();
    const mouseWheel = event.deltaMode === 1 || (event.deltaX === 0 && Number.isInteger(event.deltaY) && Math.abs(event.deltaY) >= 100);
    if (event.ctrlKey || mouseWheel) {
      const rect = graph.querySelector("#cyHost").getBoundingClientRect();
      zoomF *= Math.exp(-event.deltaY * (event.ctrlKey ? 0.01 : 0.0015));
      zoomAt = { x: event.clientX - rect.left, y: event.clientY - rect.top };
    } else {
      panX -= event.deltaX;
      panY -= event.deltaY;
    }
    if (!wheelRaf) wheelRaf = requestAnimationFrame(flushWheel);
  }, { capture: true, passive: false });
  cy.on("viewport", onMapMove);
  cy.on("dragfree", updateMap);
  cy.on("mouseover", "node", (event) => {
    const node = event.target;
    if (cy.elements(".hl").length) return;
    node.connectedEdges().removeClass("cull");
    node.connectedEdges().addClass("hl");
  });
  cy.on("mouseout", "node", (event) => {
    if (cy.elements(".dim").length) return;
    const edges = event.target.connectedEdges();
    edges.removeClass("hl");
    cullEdges(edges);
  });
}

function shortName(name) {
  const t = String(name).normalize("NFC");
  return t.length > 42 ? t.slice(0, 40).trimEnd() + "\u2026" : t;
}

let floatRaf = null;
let floatStartTimer = null;
let graphBuildToken = 0; // bumped on every phase switch so a stale deferred build can bail out

// Nodes drift gently on small circular orbits, each with its own phase and radius.
// The motion never jumps: pausing (while the map moves, animates or is zoomed far out) is a
// speed that eases to 0 on a virtual clock rather than a hard stop, and each node's offset is
// low-pass filtered, so anything that was skipped or stale glides back in instead of snapping.
function startFloating() {
  cancelAnimationFrame(floatRaf);
  if (REDUCED_MOTION || !cy) return;
  const instance = cy;
  const base = new Map();
  instance.nodes(":childless").forEach((n, i) => {
    base.set(n.id(), { x: n.position("x"), y: n.position("y"), ox: 0, oy: 0, r: 5 + (i % 4) * 2, ph: i * 1.7, sp: 0.00035 + (i % 5) * 0.00005 });
  });
  instance.on("dragfree", "node", (e) => {
    const b = base.get(e.target.id());
    if (!b) return;
    b.x = e.target.position("x") - b.ox; // keep the current offset, rebase around the drop point
    b.y = e.target.position("y") - b.oy;
  });
  let last = performance.now(), vt = 0, speed = 0, amp = 0;
  const tick = (t) => {
    if (cy !== instance) return;
    floatRaf = requestAnimationFrame(tick);
    if (t - last < 33) return; // ~30fps
    const dt = Math.min(t - last, 100); // a long gap (hidden tab) must not leap the clock
    last = t;
    const want = (moving || document.hidden || instance.zoom() < 0.3 || instance.animated()) ? 0 : 1;
    speed += (want - speed) * (1 - Math.exp(-dt / 160));
    amp += (1 - amp) * (1 - Math.exp(-dt / 600));
    if (speed < 0.01) return; // effectively paused: nothing to update
    vt += dt * speed;
    const follow = 1 - Math.exp(-dt / 120);
    const ext = instance.extent();
    instance.batch(() => {
      instance.nodes(":childless").forEach((n) => {
        if (n.grabbed()) return;
        const b = base.get(n.id());
        if (b.x < ext.x1 - 150 || b.x > ext.x2 + 150 || b.y < ext.y1 - 150 || b.y > ext.y2 + 150) return;
        b.ox += (Math.cos(vt * b.sp + b.ph) * b.r * amp - b.ox) * follow;
        b.oy += (Math.sin(vt * b.sp + b.ph) * b.r * amp - b.oy) * follow;
        n.position({ x: b.x + b.ox, y: b.y + b.oy });
      });
    });
  };
  floatRaf = requestAnimationFrame(tick);
}

function setGraphPhase() {
  setHint("graph");
  switching = true;
  termPhase = false;
  graphPhase = true;
  document.body.classList.remove("term-phase");
  document.body.classList.add("graph-phase");
  window.scrollTo({ top: 0, behavior: "instant" });

  const depths = depthMap();
  const linked = new Set();
  data.edges.forEach((e) => { linked.add(e.source); linked.add(e.target); });
  const maxDepth = Math.max(0, ...depths.values());
  const groupIds = [...new Set(data.courses.map((c) => c.group_id || "Other"))].sort();
  const colorOf = (g) => GROUP_COLORS[groupIds.indexOf(g) % GROUP_COLORS.length];

  const graph = graphScroller();
  graph.innerHTML = '<button id="graphBack" type="button">&larr; Back to categories</button>' +
    '<div id="graphLegend"></div><div id="cyHost"></div>';
  graph.querySelector("#graphBack").addEventListener("click", () => {
    flashTransition();
    setPhase(false);
  });
  graph.querySelector("#graphLegend").innerHTML = groupIds
    .map((g) => `<span><i style="background:${colorOf(g)}"></i>${escapeHtml(shortCategory(g))}</span>`)
    .join("");

  const elements = [];
  groupIds.forEach((g) => {
    elements.push({ group: "nodes", data: { id: "grp:" + g, label: shortCategory(g), color: colorOf(g) } });
  });
  data.courses.forEach((c) => {
    const g = c.group_id || "Other";
    elements.push({
      group: "nodes",
      data: { id: c.id, parent: "grp:" + g, label: `${c.id}\n${shortName(c.name)}`, color: colorOf(g), statusColor: statusColorOf(c), critical: c.slack === 0 ? 1 : 0, passed: c.passed ? 1 : 0, scheduled: c.term ? 1 : 0, term: c.term, credits: c.credits },
    });
  });
  data.edges.forEach((e, i) => {
    elements.push({ group: "edges", data: { id: "e" + i, source: e.source, target: e.target } });
  });

  // The heavy part (cytoscape init + layout + first paint) runs a couple of frames later, while
  // the flash is covering the screen and #cyHost is still invisible. The fade-in then starts
  // from a fully painted frame, so the user never sees the hitch.
  const token = ++graphBuildToken;
  const hostEl = graph.querySelector("#cyHost");
  hostEl.classList.add("booting");
  const build = () => {
  if (token !== graphBuildToken || !graphPhase) return;
  cy?.destroy();
  cy = cytoscape({
    container: hostEl,
    elements,
    layout: { name: "null" },
    wheelSensitivity: 0.12,
    minZoom: 0.1,
    maxZoom: 2,
    pixelRatio: Math.min(window.devicePixelRatio || 1, 2),
    motionBlur: false,
    style: [
      { selector: "node", style: {
        shape: "ellipse", width: 120, height: 120, "background-color": "#fff",
        "border-width": 8, "border-color": "data(statusColor)",
        "underlay-shape": "ellipse", "underlay-color": "#f0a43a", "underlay-opacity": "data(critical)", "underlay-padding": 8,
        label: "data(label)",
        "text-wrap": "wrap", "text-max-width": 220, "text-valign": "bottom", "text-halign": "center", "text-margin-y": 10,
        "font-family": "Inter, 'Segoe UI', 'Noto Sans', 'DejaVu Sans', Arial, sans-serif",
        "font-size": 17, "font-weight": 700, color: "#17213c", "min-zoomed-font-size": 7,
        "text-background-color": "#fff", "text-background-opacity": 0.85, "text-background-padding": 3, "text-background-shape": "round-rectangle",
        opacity: 0.55,
        "transition-property": "opacity, border-width, border-color, underlay-opacity", "transition-duration": "0.22s", "transition-timing-function": "ease-out" } },
      { selector: "node:parent", style: {
        shape: "ellipse", "background-color": "data(color)", "background-opacity": 0.07,
        "border-width": 2, "border-color": "data(color)", "border-opacity": 0.5,
        "underlay-opacity": 0, padding: 40,
        label: "data(label)", "text-valign": "top", "text-halign": "center", "text-margin-y": -12,
        "font-size": 34, "font-weight": 900, color: "data(color)", opacity: 1,
        "text-background-opacity": 0, "min-zoomed-font-size": 0 } },
      { selector: "node[scheduled = 1]", style: { opacity: 1 } },
      { selector: "node[passed = 1]", style: { "background-color": "#e3f6ec", opacity: 1 } },
      { selector: "edge", style: {
        width: 2, "line-color": "#abb5ca", "target-arrow-color": "#abb5ca", "target-arrow-shape": "triangle",
        "curve-style": "bezier", opacity: 0.6,
        "transition-property": "opacity, line-color, target-arrow-color", "transition-duration": "0.22s", "transition-timing-function": "ease-out" } },
      { selector: "edge.moving", style: { "curve-style": "haystack", "haystack-radius": 0, "target-arrow-shape": "none", width: 1.5 } },
      { selector: "edge.cull", style: { display: "none" } },
      { selector: ".dim", style: { opacity: 0.12 } },
      { selector: "node.dim", style: { "underlay-opacity": 0 } },
      { selector: "node.hl", style: { opacity: 1, "border-width": 5 } },
      { selector: "edge.hl", style: { "line-color": "#3157d5", "target-arrow-color": "#3157d5", width: 4, opacity: 1 } },
      { selector: "edge.up", style: { "line-color": "#d54a7a", "target-arrow-color": "#d54a7a", width: 4, opacity: 1 } },
    ],
  });

  cy.on("tap", "node", (event) => {
    const node = event.target;
    const pre = node.predecessors();
    const suc = node.successors();
    cy.batch(() => {
      cy.elements().removeClass("hl up").addClass("dim");
      cy.nodes(":parent").removeClass("dim");
      node.removeClass("dim").addClass("hl");
      pre.removeClass("dim").addClass("hl");
      suc.removeClass("dim").addClass("hl");
      pre.edges().addClass("up");
      cy.elements(".hl").edges().removeClass("cull");
    });
    focusNode(node);
  });
  cy.on("tapstart", () => { if (cy.animated()) cy.stop(); });
  cy.on("tap", (event) => {
    if (event.target === cy) { cy.batch(() => cy.elements().removeClass("hl up dim")); updateMap(); }
  });
  cy.on("mouseover", "node", (event) => {
    const n = event.target.data();
    graph.querySelector("#cyHost").title = `${n.label.replace("\n", " - ")} | ${n.credits} TC | ${n.term ? "Term " + n.term : "Unavailable"}`;
  });
  setupMapBehaviour(graph);

  const instance = cy;
  // Each category is laid out as concentric rings (a circle), then the circles are shelf-packed.
  const STEP = 170;
  const blocks = groupIds.map((g) => {
    const kids = instance.nodes(":childless").filter((n) => n.data("parent") === "grp:" + g)
      .sort((a, b) => b.degree() - a.degree());
    const pos = [];
    let placed = 0, ring = 0, radius = 0;
    while (placed < kids.length) {
      const r = ring === 0 && kids.length === 1 ? 0 : 150 + ring * 190;
      const cap = r === 0 ? 1 : Math.max(1, Math.floor((2 * Math.PI * r) / STEP));
      const take = Math.min(cap, kids.length - placed);
      for (let k = 0; k < take; k++) {
        const a = (2 * Math.PI * k) / take + ring * 0.5;
        pos.push({ n: kids[placed + k], x: Math.cos(a) * r, y: Math.sin(a) * r });
      }
      placed += take; radius = r; ring++;
    }
    return { pos, outer: radius + 60 + 90 };
  }).filter((b) => b.pos.length).sort((a, b) => b.outer - a.outer);
  const area = blocks.reduce((t, b) => t + (2 * b.outer) ** 2, 0);
  const rowWidth = Math.max(blocks[0] ? 2 * blocks[0].outer : 0, Math.sqrt(area) * 1.2);
  let cx = 0, cyY = 0, rowH = 0;
  blocks.forEach((b) => {
    if (cx > 0 && cx + 2 * b.outer > rowWidth) { cx = 0; cyY += rowH + 60; rowH = 0; }
    b.pos.forEach((p) => p.n.position({ x: cx + b.outer + p.x, y: cyY + b.outer + p.y }));
    cx += 2 * b.outer + 60;
    rowH = Math.max(rowH, 2 * b.outer);
  });
  const hub = instance.nodes(":childless").sort((a, b) => b.degree() - a.degree())[0];
  instance.zoom(1);
  if (hub) instance.center(hub); else instance.center();
  updateMap();

  let revealed = false;
  const reveal = () => {
    if (revealed || token !== graphBuildToken || cy !== instance) return;
    revealed = true;
    hostEl.classList.remove("booting");
    if (!REDUCED_MOTION) {
      hostEl.classList.add("revealing");
      hostEl.addEventListener("animationend", () => hostEl.classList.remove("revealing"), { once: true });
    }
    lastY = window.scrollY;
    switching = false;
    clearTimeout(floatStartTimer);
    floatStartTimer = setTimeout(() => { if (cy === instance) startFloating(); }, REDUCED_MOTION ? 0 : 500);
  };
  // wait for cytoscape's first real paint, then one more frame so it is committed
  instance.one("render", () => requestAnimationFrame(reveal));
  setTimeout(reveal, 400); // safety net if "render" never fires
  };
  requestAnimationFrame(() => requestAnimationFrame(build));
}

const PHASE_HINTS = {
  categories: "Categories · scroll to the top for terms · drag right for graph",
  terms: "Terms · scroll down for categories · drag right for graph",
  graph: "",
};

$("#graphBtn").addEventListener("click", () => {
  if (graphPhase || switching) return;
  flashTransition();
  setGraphPhase();
});

function setHint(phase) {
  $("#phaseHint").textContent = PHASE_HINTS[phase];
}

function setPhase(toTerms) {
  setHint(toTerms ? "terms" : "categories");
  switching = true;
  graphPhase = false;
  graphBuildToken++;
  clearTimeout(floatStartTimer);
  cancelAnimationFrame(floatRaf);
  document.body.classList.remove("graph-phase");
  if (cy) { cy.destroy(); cy = null; }
  termPhase = toTerms;
  document.body.classList.toggle("term-phase", toTerms);
  placeCards(toTerms);

  // Terms: land at the bottom so scrolling up walks back through the timeline.
  const top = toTerms ? document.documentElement.scrollHeight - window.innerHeight : 0;
  window.scrollTo({ top, behavior: "instant" });

  requestAnimationFrame(() => {
    lastY = window.scrollY;
    switching = false;
  });
}

function placeCards(toTerms) {
  data.courses.forEach((course, index) => {
    const allCards = [...document.querySelectorAll(
      `.course-card[data-id="${CSS.escape(course.id)}"]`,
    )];
    allCards.forEach((copy) => {
      if (copy.dataset.original !== "true") copy.remove();
    });
    const card = document.querySelector(
      `.course-card[data-id="${CSS.escape(course.id)}"][data-original="true"]`,
    );
    if (!card) return;

    if (!toTerms) {
      const grid = document.querySelector(
        `.category-band[data-group="${CSS.escape(course.group_id || "Other")}"] .category-course-grid`,
      );
      if (grid) grid.appendChild(card);
      return;
    }

    if (course.term) {
      const grid = document.querySelector(`.term-band[data-term="${course.term}"] .category-course-grid`);
      if (grid) {
        card.classList.remove("visible");
        card.style.transitionDelay = `${Math.min(index % 8, 7) * 45}ms`;
        grid.appendChild(card);
        revealObserver.observe(card);
      }
      return;
    }

    const offeredTerms = course.offered_terms || [];
    const targetTerms = offeredTerms.length ? offeredTerms : [0];
    targetTerms.forEach((term, copyIndex) => {
      const copy = copyIndex === 0 ? card : card.cloneNode(true);
      if (copyIndex > 0) copy.dataset.original = "false";
      const grid = document.querySelector(`.term-band[data-term="${term}"] .category-course-grid`);
      if (!grid) return;
      copy.classList.remove("visible");
      copy.style.transitionDelay = `${Math.min((index + copyIndex) % 8, 7) * 45}ms`;
      grid.appendChild(copy);
      revealObserver.observe(copy);
    });
  });
}

$("#hideUnavailable").addEventListener("change", (event) => {
  document.body.classList.toggle("hide-unavailable", event.target.checked);
});

loadData();
