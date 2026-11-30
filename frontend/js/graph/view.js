// The prerequisite graph: a Cytoscape map with category circles, focus-on-tap, a zoom HUD and
// trackpad-friendly panning. One instance lives for the page; open()/close() build and tear
// down the Cytoscape instance, so listeners attached in the constructor are added exactly once.
import { GRAPH, REDUCED_MOTION, STATUS_LABELS } from "../config.js";
import { el } from "../dom.js";
import { describeGroups, groupOf, shortCategory, shortName, statusColorOf, statusOf } from "../model.js";
import { Floating } from "./floating.js";
import { layoutCategories } from "./layout.js";
import { palette } from "../theme.js";
import { buildStyle } from "./style.js";

const GRID_PX = 48;
const clamp = (value, min, max) => Math.min(max, Math.max(min, value));

function buildElements(data, { ids, colorOf }) {
  const nodes = ids.map((id) => ({
    group: "nodes",
    data: { id: `grp:${id}`, label: shortCategory(id), color: colorOf(id) },
  }));
  for (const course of data.courses) {
    const groupId = groupOf(course);
    nodes.push({
      group: "nodes",
      data: {
        id: course.id,
        parent: `grp:${groupId}`,
        label: `${course.id}\n${shortName(course.name)}`,
        color: colorOf(groupId),
        statusColor: statusColorOf(course),
        critical: course.critical ? 1 : 0,
        passed: course.passed ? 1 : 0,
        scheduled: statusOf(course) === "scheduled" ? 1 : 0,
        status: statusOf(course),
        term: course.term,
        credits: course.credits,
      },
    });
  }
  const edges = data.edges.map((edge, i) => ({
    group: "edges",
    data: { id: `e${i}`, source: edge.source, target: edge.target },
  }));
  return [...nodes, ...edges];
}

export class GraphView {
  constructor(root, { onBack }) {
    this.root = root;
    this.onBack = onBack;
    this.token = 0; // bumped on every open/close so a stale deferred build can bail out
    this.cy = null;
    this.host = null;
    this.zoomReadout = null;
    this.floating = null;
    this.moving = false;
    this.clamping = false;
    this.moveTimer = 0;
    this.floatTimer = 0;
    this.wheel = { raf: 0, panX: 0, panY: 0, zoomFactor: 1, zoomAt: null };

    // Added once: the root element outlives every Cytoscape instance.
    root.addEventListener("wheel", (event) => this.#onWheel(event), { capture: true, passive: false });
  }

  /** Resolves once the first frame is painted (or the build was cancelled). */
  open(data) {
    const token = ++this.token;
    const groups = describeGroups(data.courses);
    this.#mountChrome(groups);

    return new Promise((resolve) => {
      // Cytoscape's init + layout + first paint is the heavy part. Run it a couple of frames
      // later, while the transition flash covers the screen and the host is still invisible.
      requestAnimationFrame(() => requestAnimationFrame(() => {
        if (token !== this.token) return resolve();
        this.#init(data, groups, token, resolve);
      }));
    });
  }

  close() {
    this.token++;
    clearTimeout(this.moveTimer);
    clearTimeout(this.floatTimer);
    cancelAnimationFrame(this.wheel.raf);
    this.wheel = { raf: 0, panX: 0, panY: 0, zoomFactor: 1, zoomAt: null };
    this.floating?.stop();
    this.floating = null;
    this.cy?.destroy();
    this.cy = null;
    this.host = null;
    this.moving = false;
    this.root.replaceChildren();
  }

  // ---- DOM chrome -------------------------------------------------------------------------

  #mountChrome({ ids, colorOf }) {
    const back = el("button", { attrs: { id: "graphBack", type: "button" }, text: "← Back to categories" });
    back.addEventListener("click", () => this.onBack());

    const legend = el("div", { attrs: { id: "graphLegend" } }, ids.map((id) => {
      const swatch = el("i");
      swatch.style.background = colorOf(id);
      return el("span", {}, [swatch, shortCategory(id)]);
    }));

    this.host = el("div", { class: "booting", attrs: { id: "cyHost" } });
    this.root.replaceChildren(back, legend, this.host, this.#buildHud());
  }

  #buildHud() {
    const button = (label, text, attrs) => el("button", { attrs: { type: "button", "aria-label": label, ...attrs }, text });
    this.zoomReadout = el("span", { attrs: { id: "mapZoom" } });
    const hud = el("div", { attrs: { id: "mapHud" } }, [
      button("Zoom in", "+", { "data-z": GRAPH.zoomInFactor }),
      this.zoomReadout,
      button("Zoom out", "−", { "data-z": GRAPH.zoomOutFactor }),
      button("Fit all", palette().fitLabel, { "data-fit": "1" }),
    ]);
    hud.addEventListener("click", (event) => {
      const btn = event.target.closest("button");
      if (!btn || !this.cy) return;
      if (btn.dataset.fit) this.#fit();
      else this.#zoomBy(parseFloat(btn.dataset.z));
    });
    return hud;
  }

  // ---- Cytoscape setup --------------------------------------------------------------------

  #init(data, groups, token, resolve) {
    this.cy?.destroy();
    const cy = (this.cy = cytoscape({
      container: this.host,
      elements: buildElements(data, groups),
      layout: { name: "null" },
      wheelSensitivity: GRAPH.wheelSensitivity,
      minZoom: GRAPH.minZoom,
      maxZoom: GRAPH.maxZoom,
      pixelRatio: Math.min(window.devicePixelRatio || 1, 2),
      motionBlur: false,
      style: buildStyle(),
    }));
    this.floating = new Floating(cy, { isMoving: () => this.moving });

    this.#bindFocus(cy);
    this.#bindMap(cy);

    layoutCategories(cy, groups.ids);
    const hub = cy.nodes(":childless").sort((a, b) => b.degree() - a.degree())[0];
    cy.zoom(1);
    if (hub) cy.center(hub);
    else cy.center();
    this.#updateMap();

    this.#revealWhenPainted(cy, token, resolve);
  }

  #revealWhenPainted(cy, token, resolve) {
    let revealed = false;
    const reveal = () => {
      if (revealed) return;
      revealed = true;
      if (token === this.token && this.cy === cy) {
        const host = this.host;
        host.classList.remove("booting");
        if (!REDUCED_MOTION) {
          host.classList.add("revealing");
          host.addEventListener("animationend", () => host.classList.remove("revealing"), { once: true });
        }
        clearTimeout(this.floatTimer);
        this.floatTimer = setTimeout(() => this.floating?.start(), REDUCED_MOTION ? 0 : GRAPH.floatStartDelayMs);
      }
      resolve();
    };
    // wait for the first real paint, then one more frame so it is committed
    cy.one("render", () => requestAnimationFrame(reveal));
    setTimeout(reveal, GRAPH.revealFallbackMs); // safety net if "render" never fires
  }

  #bindFocus(cy) {
    cy.on("tap", "node", (event) => {
      const node = event.target;
      const predecessors = node.predecessors();
      const successors = node.successors();
      cy.batch(() => {
        cy.elements().removeClass("hl up").addClass("dim");
        cy.nodes(":parent").removeClass("dim");
        node.removeClass("dim").addClass("hl");
        predecessors.removeClass("dim").addClass("hl");
        successors.removeClass("dim").addClass("hl");
        predecessors.edges().addClass("up");
        cy.elements(".hl").edges().removeClass("cull");
      });
      this.#focusNode(node);
    });
    cy.on("tapstart", () => { if (cy.animated()) cy.stop(); });
    cy.on("tap", (event) => {
      if (event.target !== cy) return;
      cy.batch(() => cy.elements().removeClass("hl up dim"));
      this.#updateMap();
    });
    cy.on("mouseover", "node", (event) => {
      const n = event.target.data();
      if (!this.host) return;
      this.host.title = `${n.label.replace("\n", " - ")} | ${n.credits} TC | ${n.term ? `Term ${n.term}` : STATUS_LABELS[n.status]}`;
    });
  }

  #bindMap(cy) {
    cy.on("viewport", () => this.#onMapMove());
    cy.on("dragfree", () => this.#updateMap());
    cy.on("mouseover", "node", (event) => {
      if (cy.elements(".hl").length) return;
      const edges = event.target.connectedEdges();
      edges.removeClass("cull");
      edges.addClass("hl");
    });
    cy.on("mouseout", "node", (event) => {
      if (cy.elements(".dim").length) return;
      const edges = event.target.connectedEdges();
      edges.removeClass("hl");
      this.#cullEdges(edges);
    });
  }

  // ---- edge level-of-detail ---------------------------------------------------------------
  // Cheap straight lines while the map moves, full curves with arrows once it settles, and
  // only edges that touch the viewport are drawn at all.

  #cullEdges(edges) {
    const cy = this.cy;
    const ext = cy.extent();
    const focused = cy.elements(".hl").length > 0;
    const farAway = cy.zoom() < GRAPH.lodZoom && !focused;
    const { cullMarginX: mx, cullMarginY: my } = GRAPH;
    cy.batch(() => {
      edges.forEach((edge) => {
        if (edge.hasClass("hl")) { edge.removeClass("cull"); return; }
        const a = edge.source().position();
        const b = edge.target().position();
        const visible =
          Math.max(a.x, b.x) + mx >= ext.x1 && Math.min(a.x, b.x) - mx <= ext.x2 &&
          Math.max(a.y, b.y) + my >= ext.y1 && Math.min(a.y, b.y) - my <= ext.y2;
        const cull = !visible || farAway;
        if (edge.hasClass("cull") !== cull) edge.toggleClass("cull", cull); // skip no-op style invalidation
      });
    });
  }

  #syncGrid() {
    if (!this.host || !this.cy) return;
    const zoom = this.cy.zoom();
    const pan = this.cy.pan();
    this.host.style.backgroundSize = `${GRID_PX * zoom}px ${GRID_PX * zoom}px`;
    this.host.style.backgroundPosition = `${pan.x}px ${pan.y}px`;
  }

  #updateMap() {
    const cy = this.cy;
    if (!cy) return;
    cy.batch(() => {
      this.#cullEdges(cy.edges());
      cy.edges(".moving").removeClass("moving");
    });
    this.moving = false;
    if (this.zoomReadout) this.zoomReadout.textContent = `${Math.round(cy.zoom() * 100)}%`;
    this.#syncGrid();
  }

  #onMapMove() {
    const cy = this.cy;
    if (!cy) return;
    this.#keepVisible();
    this.#syncGrid();
    if (!this.moving) {
      this.moving = true;
      // Straight-line mode is only for free panning. During an animated glide to a node, or
      // while a focus is active, swapping every edge's shape is itself a visible snap.
      if (!cy.animated() && !cy.elements(".hl").length) {
        cy.batch(() => cy.edges().not(".cull").addClass("moving"));
      }
    }
    clearTimeout(this.moveTimer);
    this.moveTimer = setTimeout(() => this.#updateMap(), GRAPH.moveSettleMs);
  }

  /** Never let the whole graph be panned out of sight. */
  #keepVisible() {
    const cy = this.cy;
    if (this.clamping) return;
    const b = cy.elements().renderedBoundingBox();
    if (![b.x1, b.y1, b.x2, b.y2].every(Number.isFinite)) return;

    const margin = GRAPH.keepVisibleMargin;
    let dx = 0;
    let dy = 0;
    if (b.x2 < margin) dx = margin - b.x2;
    else if (b.x1 > cy.width() - margin) dx = cy.width() - margin - b.x1;
    if (b.y2 < margin) dy = margin - b.y2;
    else if (b.y1 > cy.height() - margin) dy = cy.height() - margin - b.y1;
    if (!dx && !dy) return;

    this.clamping = true;
    const pan = cy.pan();
    cy.pan({ x: pan.x + dx, y: pan.y + dy });
    this.clamping = false;
  }

  // ---- camera -----------------------------------------------------------------------------

  #focusNode(node) {
    const cy = this.cy;
    cy.stop(); // drop any running glide; cytoscape would otherwise queue the new one behind it
    const zoom = Math.max(cy.zoom(), GRAPH.focusMinZoom);
    if (REDUCED_MOTION) {
      const p = node.position();
      cy.viewport({ zoom, pan: { x: cy.width() / 2 - p.x * zoom, y: cy.height() / 2 - p.y * zoom } });
    } else {
      cy.animate({ zoom, center: { eles: node } }, { duration: GRAPH.glideMs, easing: "ease-out-cubic" });
    }
  }

  #fit() {
    const cy = this.cy;
    cy.stop();
    if (REDUCED_MOTION) cy.fit(undefined, palette().fitPadding);
    else cy.animate({ fit: { eles: cy.elements(), padding: palette().fitPadding } }, { duration: GRAPH.glideMs, easing: "ease-out-cubic" });
  }

  #zoomBy(factor) {
    const cy = this.cy;
    cy.stop();
    const zoom = clamp(cy.zoom() * factor, cy.minZoom(), cy.maxZoom());
    const options = { zoom, renderedPosition: { x: cy.width() / 2, y: cy.height() / 2 } };
    if (REDUCED_MOTION) cy.zoom(options);
    else cy.animate(options, { duration: GRAPH.zoomGlideMs, easing: "ease-out-cubic" });
  }

  // Two-finger trackpad scroll pans the map; pinch (ctrl+wheel) and a classic mouse wheel zoom.
  // Trackpads fire wheel events faster than the screen refreshes, and applying each one forces
  // a redraw, so they are accumulated and applied once per frame.
  #onWheel(event) {
    if (!this.cy || !this.host) return;
    event.preventDefault();
    event.stopPropagation(); // keep the page-level phase gestures out of the map

    const w = this.wheel;
    const mouseWheel =
      event.deltaMode === 1 || (event.deltaX === 0 && Number.isInteger(event.deltaY) && Math.abs(event.deltaY) >= 100);
    if (event.ctrlKey || mouseWheel) {
      const rect = this.host.getBoundingClientRect();
      w.zoomFactor *= Math.exp(-event.deltaY * (event.ctrlKey ? GRAPH.wheelZoomPinch : GRAPH.wheelZoomMouse));
      w.zoomAt = { x: event.clientX - rect.left, y: event.clientY - rect.top };
    } else {
      w.panX -= event.deltaX;
      w.panY -= event.deltaY;
    }
    if (!w.raf) w.raf = requestAnimationFrame(() => this.#flushWheel());
  }

  #flushWheel() {
    const w = this.wheel;
    const { panX, panY, zoomFactor, zoomAt } = w;
    w.raf = 0;
    w.panX = w.panY = 0;
    w.zoomFactor = 1;
    w.zoomAt = null;

    const cy = this.cy;
    if (!cy) return;
    if (cy.animated()) cy.stop(); // user input wins over a running glide
    if (zoomAt) cy.zoom({ level: clamp(cy.zoom() * zoomFactor, cy.minZoom(), cy.maxZoom()), renderedPosition: zoomAt });
    if (panX || panY) cy.panBy({ x: panX, y: panY });
  }
}
