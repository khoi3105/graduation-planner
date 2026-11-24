import { GRAPH } from "../config.js";

/** One category as concentric rings of nodes around the origin. */
function ringBlock(nodes) {
  const { ringStep, firstRing, ringGap, blockPad } = GRAPH.layout;
  const positions = [];
  let placed = 0;
  let ring = 0;
  let radius = 0;
  while (placed < nodes.length) {
    const r = ring === 0 && nodes.length === 1 ? 0 : firstRing + ring * ringGap;
    const capacity = r === 0 ? 1 : Math.max(1, Math.floor((2 * Math.PI * r) / ringStep));
    const take = Math.min(capacity, nodes.length - placed);
    for (let k = 0; k < take; k++) {
      const angle = (2 * Math.PI * k) / take + ring * 0.5;
      positions.push({ node: nodes[placed + k], x: Math.cos(angle) * r, y: Math.sin(angle) * r });
    }
    placed += take;
    radius = r;
    ring++;
  }
  return { positions, outer: radius + blockPad };
}

/** Lay each category out as a circle, then shelf-pack the circles (largest first). */
export function layoutCategories(cy, groupIds) {
  const { blockGap, aspect } = GRAPH.layout;
  const blocks = groupIds
    .map((groupId) => {
      const members = cy
        .nodes(":childless")
        .filter((node) => node.data("parent") === `grp:${groupId}`)
        .sort((a, b) => b.degree() - a.degree())
        .toArray();
      return ringBlock(members);
    })
    .filter((block) => block.positions.length)
    .sort((a, b) => b.outer - a.outer);

  const area = blocks.reduce((total, block) => total + (2 * block.outer) ** 2, 0);
  const rowWidth = Math.max(blocks[0] ? 2 * blocks[0].outer : 0, Math.sqrt(area) * aspect);

  let x = 0;
  let y = 0;
  let rowHeight = 0;
  for (const block of blocks) {
    if (x > 0 && x + 2 * block.outer > rowWidth) {
      x = 0;
      y += rowHeight + blockGap;
      rowHeight = 0;
    }
    for (const { node, x: dx, y: dy } of block.positions) {
      node.position({ x: x + block.outer + dx, y: y + block.outer + dy });
    }
    x += 2 * block.outer + blockGap;
    rowHeight = Math.max(rowHeight, 2 * block.outer);
  }
}
