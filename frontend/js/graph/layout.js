import { GRAPH } from "../config.js";
import { groupOf } from "../model.js";

function ringBlock(courses, degree) {
  const { ringStep, firstRing, ringGap, blockPad } = GRAPH.layout;
  const positions = [];
  let placed = 0;
  let ring = 0;
  let radius = 0;
  const ordered = [...courses].sort((a, b) => degree.get(b.id) - degree.get(a.id));

  while (placed < ordered.length) {
    const r = ring === 0 && ordered.length === 1 ? 0 : firstRing + ring * ringGap;
    const capacity = r === 0 ? 1 : Math.max(1, Math.floor((2 * Math.PI * r) / ringStep));
    const take = Math.min(capacity, ordered.length - placed);
    for (let k = 0; k < take; k++) {
      const angle = (2 * Math.PI * k) / take + ring * 0.5;
      positions.push({
        course: ordered[placed + k],
        x: Math.cos(angle) * r,
        y: Math.sin(angle) * r,
      });
    }
    placed += take;
    radius = r;
    ring++;
  }
  return { positions, outer: radius + blockPad };
}

/** Place category clusters in 2D; prerequisite depth is added later by the 3D renderer. */
export function layoutCategories(courses, edges, groupIds) {
  const { blockGap, aspect } = GRAPH.layout;
  const degree = new Map(courses.map((course) => [course.id, 0]));
  const grouped = new Map(groupIds.map((id) => [id, []]));

  for (const course of courses) grouped.get(groupOf(course))?.push(course);
  for (const edge of edges) {
    degree.set(edge.source, (degree.get(edge.source) ?? 0) + 1);
    degree.set(edge.target, (degree.get(edge.target) ?? 0) + 1);
  }

  const blocks = groupIds
    .map((id) => ({ id, ...ringBlock(grouped.get(id) ?? [], degree) }))
    .filter((block) => block.positions.length)
    .sort((a, b) => b.outer - a.outer);

  // Shelf-pack the discs (largest first) for several row widths and keep the one that fills the viewport best.
  const pack = (rowWidth) => {
    const placed = [];
    let x = 0, y = 0, rowHeight = 0, w = 0;
    for (const block of blocks) {
      const width = 2 * block.radius;
      const height = width + titleMargin;
      if (x > 0 && x + width > rowWidth) { x = 0; y += rowHeight + gap; rowHeight = 0; }
      placed.push({ block, cx: x + block.radius, cy: -(y + titleMargin + block.radius) });
      w = Math.max(w, x + width);
      x += width + gap;
      rowHeight = Math.max(rowHeight, height);
    }
    return { placed, w, h: y + rowHeight };
  };
  const widest = 2 * blocks[0].radius;
  const total = blocks.reduce((t, b) => t + 2 * b.radius + gap, 0);
  let best = null;
  for (let k = 0; k <= 40; k++) {
    const trial = pack(widest + ((total - widest) * k) / 40);
    const fit = Math.min(aspect / trial.w, 1 / trial.h);          // scale at which it fits a viewport of this aspect
    if (!best || fit > best.fit) best = { ...trial, fit };
  }
  for (const { block, cx, cy } of best.placed) {
    groups.set(block.id, { x: cx, y: cy, radius: block.radius });
    for (const p of block.local) positions.set(p.id, { x: cx + p.x, y: cy - p.y });
    bounds.minX = Math.min(bounds.minX, cx - block.radius); bounds.maxX = Math.max(bounds.maxX, cx + block.radius);
    bounds.minY = Math.min(bounds.minY, cy - block.radius); bounds.maxY = Math.max(bounds.maxY, cy + block.radius);
  }
  return { positions, groups, bounds };
}

/** Longest-path levels in the prerequisite DAG, used as the 3D depth coordinate. */
export function prerequisiteDepths(courses, edges) {
  const depth = new Map(courses.map((course) => [course.id, 0]));
  const indegree = new Map(courses.map((course) => [course.id, 0]));
  const successors = new Map(courses.map((course) => [course.id, []]));

  for (const { source, target } of edges) {
    if (!successors.has(source) || !indegree.has(target)) continue;
    successors.get(source).push(target);
    indegree.set(target, indegree.get(target) + 1);
  }

  const queue = [...indegree].filter(([, count]) => count === 0).map(([id]) => id);
  for (let i = 0; i < queue.length; i++) {
    const source = queue[i];
    for (const target of successors.get(source)) {
      depth.set(target, Math.max(depth.get(target), depth.get(source) + 1));
      indegree.set(target, indegree.get(target) - 1);
      if (indegree.get(target) === 0) queue.push(target);
    }
  }
  return depth;
}

// ---- flow layout ---------------------------------------------------------------------------------
// Every course owns a rectangular "cell" (its shape plus the label hanging under it). Inside a category
// disc the cells are relaxed until none overlap, with prerequisites pulled towards the left and
// dependants towards the right, and linked courses attracted. The disc is grown until everything fits,
// then the discs are shelf-packed to the viewport's aspect ratio. Deterministic: same data, same picture.

/** Footprint of one course in world units: shape + label. */
export const CELL = { w: 310, h: 340 };

function relaxGroup(members, links, depth, discRadius) {
  const n = members.length;
  const halfDiag = Math.hypot(CELL.w, CELL.h) / 2;
  const limit = Math.max(1, discRadius - halfDiag * 0.62);
  const ds = members.map((course) => depth.get(course.id) ?? 0);
  const dMin = Math.min(...ds);
  const dMax = Math.max(...ds);
  const dMid = (dMin + dMax) / 2;
  const span = Math.max(1, dMax - dMin);
  const order = members.map((_, i) => i).sort((a, b) => ds[a] - ds[b] || a - b);
  const P = members.map((course, i) => {
    const rank = order.indexOf(i);
    const angle = rank * 2.39996323;
    const r = Math.sqrt((rank + 0.5) / n) * limit * 0.85;
    return { id: course.id, x: Math.cos(angle) * r, y: Math.sin(angle) * r, d: ds[i] };
  });
  const at = new Map(P.map((p, i) => [p.id, i]));
  const L = links
    .map((l) => [at.get(l.source), at.get(l.target)])
    .filter(([a, b]) => a !== undefined && b !== undefined);

  const iterations = 260;
  for (let it = 0; it < iterations; it++) {
    const alpha = 1 - it / iterations;
    for (const p of P) {
      p.x += (((p.d - dMid) / span) * limit * 0.9 - p.x) * 0.035 * alpha;   // prerequisites left, dependants right
      p.x *= 0.999;
      p.y *= 0.999;
    }
    for (const [a, b] of L) {                                                 // linked courses attract
      const A = P[a];
      const B = P[b];
      const dx = B.x - A.x;
      const dy = B.y - A.y;
      const dist = Math.hypot(dx, dy) || 1;
      const want = CELL.w * 1.15;
      if (dist > want) {
        const f = ((dist - want) * 0.025 * alpha) / dist;
        A.x += dx * f; A.y += dy * f; B.x -= dx * f; B.y -= dy * f;
      }
    }
    for (let pass = 0; pass < 3; pass++) {                                    // cells never overlap
      for (let i = 0; i < n; i++) {
        for (let j = i + 1; j < n; j++) {
          const dx = P[j].x - P[i].x;
          const dy = P[j].y - P[i].y;
          const ox = CELL.w - Math.abs(dx);
          const oy = CELL.h - Math.abs(dy);
          if (ox <= 0 || oy <= 0) continue;
          if (ox < oy) {
            const s = (dx >= 0 ? 1 : -1) * ox * 0.5;
            P[i].x -= s; P[j].x += s;
          } else {
            const s = (dy >= 0 || (dy === 0 && i < j) ? 1 : -1) * oy * 0.5;
            P[i].y -= s; P[j].y += s;
          }
        }
      }
    }
    for (const p of P) {                                                      // stay inside the disc
      const r = Math.hypot(p.x, p.y);
      if (r > limit) { p.x *= limit / r; p.y *= limit / r; }
    }
  }
  let overlaps = 0;
  for (let i = 0; i < n; i++) {
    for (let j = i + 1; j < n; j++) {
      if (CELL.w - Math.abs(P[j].x - P[i].x) > 6 && CELL.h - Math.abs(P[j].y - P[i].y) > 6) overlaps++;
    }
  }
  return { P, overlaps };
}

/**
 * Same result shape as layoutCategories ({ positions, groups, bounds }), in world units sized for
 * the Three.js renderer. `titleMargin` leaves room above each disc for its category title.
 */
export function layoutCategoriesFlow(courses, edges, groupIds, { aspect = 1.6, depths, titleMargin = 200, gap = 170 } = {}) {
  const depth = depths ?? prerequisiteDepths(courses, edges);
  const byGroup = new Map(groupIds.map((id) => [id, []]));
  for (const course of courses) byGroup.get(groupOf(course))?.push(course);

  const blocks = [];
  for (const [id, members] of byGroup) {
    if (!members.length) continue;
    const ids = new Set(members.map((c) => c.id));
    const links = edges.filter((e) => ids.has(e.source) && ids.has(e.target));
    let radius = Math.max(CELL.h * 0.75, Math.sqrt((members.length * CELL.w * CELL.h) / (0.5 * Math.PI)) + 120);
    let result = relaxGroup(members, links, depth, radius);
    for (let attempt = 0; attempt < 12 && result.overlaps > 0; attempt++) {
      radius *= 1.06;
      result = relaxGroup(members, links, depth, radius);
    }
    blocks.push({ id, radius, local: result.P });
  }
  blocks.sort((a, b) => b.radius - a.radius);

  const positions = new Map();
  const groups = new Map();
  const bounds = { minX: Infinity, minY: Infinity, maxX: -Infinity, maxY: -Infinity };
  if (!blocks.length) return { positions, groups, bounds: { minX: 0, minY: 0, maxX: 0, maxY: 0 } };

  const area = blocks.reduce((t, b) => t + (2 * b.radius + gap) * (2 * b.radius + titleMargin + gap), 0);
  const rowWidth = Math.max(2 * blocks[0].radius, Math.sqrt(area * aspect));
  let x = 0;
  let y = 0;
  let rowHeight = 0;
  for (const block of blocks) {
    const width = 2 * block.radius;
    const height = width + titleMargin;
    if (x > 0 && x + width > rowWidth) { x = 0; y += rowHeight + gap; rowHeight = 0; }
    const cx = x + block.radius;
    const cy = -(y + titleMargin + block.radius);
    groups.set(block.id, { x: cx, y: cy, radius: block.radius });
    for (const p of block.local) positions.set(p.id, { x: cx + p.x, y: cy - p.y });
    bounds.minX = Math.min(bounds.minX, cx - block.radius); bounds.maxX = Math.max(bounds.maxX, cx + block.radius);
    bounds.minY = Math.min(bounds.minY, cy - block.radius); bounds.maxY = Math.max(bounds.maxY, cy + block.radius);
    x += width + gap;
    rowHeight = Math.max(rowHeight, height);
  }
  return { positions, groups, bounds };
}
