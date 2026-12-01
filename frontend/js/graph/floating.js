import { FLOAT, GRAPH, REDUCED_MOTION } from "../config.js";

// Every drifting node invalidates its cached style, label layout and edges, and its category circle's
// bounds, so a redraw costs roughly in proportion to how many nodes move. Above this many on-screen
// nodes the drift is paused (it eases out) rather than making every frame heavy.
const MAX_ANIMATED = FLOAT.maxAnimated ?? 48;

/**
 * Nodes drift gently on small circular orbits, each with its own phase and radius.
 * The motion never jumps: pausing (while the map moves, animates or is zoomed far out) is a
 * speed that eases to 0 on a virtual clock rather than a hard stop, and each node's offset is
 * low-pass filtered, so anything skipped or stale glides back in instead of snapping.
 */
export class Floating {
  constructor(cy, { isMoving }) {
    this.cy = cy;
    this.isMoving = isMoving;
    this.running = false;
    this.raf = 0;
    this.base = new Map();
    this.entries = []; // [{ node, b }] built once, so a tick never re-runs a selector
    this.visible = [];
    this.onDragFree = (event) => {
      const b = this.base.get(event.target.id());
      if (!b) return;
      b.x = event.target.position("x") - b.ox; // keep the current offset, rebase around the drop point
      b.y = event.target.position("y") - b.oy;
    };
  }

  start() {
    this.stop();
    if (REDUCED_MOTION || this.cy.destroyed()) return;
    const cy = this.cy;

    cy.nodes(":childless").forEach((node, i) => {
      const b = {
        x: node.position("x"), y: node.position("y"), ox: 0, oy: 0,
        r: FLOAT.radiusBase + (i % FLOAT.radiusVariants) * FLOAT.radiusStep,
        ph: i * FLOAT.phaseStep,
        sp: FLOAT.baseSpeed + (i % FLOAT.speedVariants) * FLOAT.speedStep,
      };
      this.base.set(node.id(), b);
      this.entries.push({ node, b });
    });
    cy.on("dragfree", "node", this.onDragFree);

    let last = performance.now();
    let virtualTime = 0;
    let speed = 0;
    let amp = 0;
    this.running = true;

    const tick = (t) => {
      if (!this.running) return;
      this.raf = requestAnimationFrame(tick);
      if (t - last < FLOAT.frameMs) return;
      const dt = Math.min(t - last, FLOAT.maxDtMs); // a long gap (hidden tab) must not leap the clock
      last = t;

      const idle = this.isMoving() || document.hidden || cy.zoom() < GRAPH.lodZoom || cy.animated();
      // Which nodes are on screen. Skipped only when already fully stopped and still idle.
      let visible = this.visible;
      visible.length = 0;
      if (!idle || speed >= FLOAT.minSpeed) {
        const ext = cy.extent();
        const m = FLOAT.cullMargin;
        for (const entry of this.entries) {
          const b = entry.b;
          if (b.x < ext.x1 - m || b.x > ext.x2 + m || b.y < ext.y1 - m || b.y > ext.y2 + m) continue;
          if (!entry.node.grabbed()) visible.push(entry);
        }
      }
      const paused = idle || visible.length > MAX_ANIMATED;
      speed += ((paused ? 0 : 1) - speed) * (1 - Math.exp(-dt / FLOAT.speedEaseMs));
      amp += (1 - amp) * (1 - Math.exp(-dt / FLOAT.ampEaseMs));
      if (speed < FLOAT.minSpeed || !visible.length) return;

      virtualTime += dt * speed;
      const follow = 1 - Math.exp(-dt / FLOAT.followMs);
      cy.batch(() => {
        for (const { node, b } of visible) {
          b.ox += (Math.cos(virtualTime * b.sp + b.ph) * b.r * amp - b.ox) * follow;
          b.oy += (Math.sin(virtualTime * b.sp + b.ph) * b.r * amp - b.oy) * follow;
          node.position({ x: b.x + b.ox, y: b.y + b.oy });
        }
      });
    };
    this.raf = requestAnimationFrame(tick);
  }

  stop() {
    this.running = false;
    cancelAnimationFrame(this.raf);
    if (!this.cy.destroyed()) this.cy.off("dragfree", "node", this.onDragFree);
    this.base.clear();
    this.entries = [];
    this.visible = [];
  }
}
