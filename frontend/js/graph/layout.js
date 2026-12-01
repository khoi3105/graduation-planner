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

  const area = blocks.reduce((total, block) => total + (2 * block.outer) ** 2, 0);
  const rowWidth = Math.max(blocks[0] ? 2 * blocks[0].outer : 0, Math.sqrt(area) * aspect);
  const positions = new Map();
  const groups = new Map();
  let x = 0;
  let y = 0;
  let rowHeight = 0;
  let bounds = { minX: Infinity, minY: Infinity, maxX: -Infinity, maxY: -Infinity };

  for (const block of blocks) {
    if (x > 0 && x + 2 * block.outer > rowWidth) {
      x = 0;
      y += rowHeight + blockGap;
      rowHeight = 0;
    }
    const center = { x: x + block.outer, y: y + block.outer };
    groups.set(block.id, { ...center, radius: block.outer });
    for (const point of block.positions) {
      const position = { x: center.x + point.x, y: center.y + point.y };
      positions.set(point.course.id, position);
      bounds.minX = Math.min(bounds.minX, position.x);
      bounds.maxX = Math.max(bounds.maxX, position.x);
      bounds.minY = Math.min(bounds.minY, position.y);
      bounds.maxY = Math.max(bounds.maxY, position.y);
    }
    x += 2 * block.outer + blockGap;
    rowHeight = Math.max(rowHeight, 2 * block.outer);
  }

  if (!Number.isFinite(bounds.minX)) bounds = { minX: 0, minY: 0, maxX: 0, maxY: 0 };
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
