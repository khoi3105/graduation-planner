// Layout used while a course is selected: the course sits in the middle, everything it depends on
// fans out in columns to the left, everything it unlocks in columns to the right. Cells are sized from
// the real label blocks, so no two labels in the group can overlap. Pure functions, no three.js.

const clamp = (value, min, max) => Math.min(max, Math.max(min, value));

export const FOCUS = {
  fontSize: 38, // must match NAME_FONT in three-renderer.js
  targetTextPx: 18, // preferred on-screen label text height
  minTextPx: 11, // never zoom out further than this; very large chains are panned instead
  centredTextPx: 13, // keep the clicked course dead centre only while text stays at least this big
  maxLabelScale: 3.4,
  maxPpu: 0.75, // a lone course is not blown up to fill the screen
  shapeTop: 135, // shape + rings above the centre, world units
  shapeWidth: 270,
  focusScale: 1.18, // the selected course is drawn this much larger
  columnGap: 230, // room for arrows between prerequisite levels
  wrapGap: 80, // between wrapped sub-columns of one level
  rowGap: 56,
};

/** Longest-path distance from the focus, following one direction of the prerequisite graph. */
function levelsFrom(focus, adjacency, skip) {
  const members = new Set([focus]);
  const queue = [focus];
  for (let i = 0; i < queue.length; i++) {
    for (const next of adjacency.get(queue[i]) ?? []) {
      if (members.has(next) || skip.has(next)) continue;
      members.add(next);
      queue.push(next);
    }
  }
  const level = new Map(queue.map((id) => [id, id === focus ? 0 : 1]));
  // bounded relaxation, so bad data containing a cycle cannot loop forever
  for (let pass = 0; pass < members.size; pass++) {
    let changed = false;
    for (const id of queue) {
      for (const next of adjacency.get(id) ?? []) {
        if (next === focus || !members.has(next)) continue;
        if (level.get(next) < level.get(id) + 1 && level.get(id) + 1 < members.size) {
          level.set(next, level.get(id) + 1);
          changed = true;
        }
      }
    }
    if (!changed) break;
  }
  level.delete(focus);
  return level;
}

/** Columns from the focus outwards, each ordered to follow its neighbours and so reduce crossings. */
function columnsFor(level, towardsFocus, focus) {
  const columns = [];
  for (const [id, k] of level) (columns[k - 1] ||= []).push(id);
  const rank = new Map([[focus, 0.5]]);
  return columns.filter(Boolean).map((ids) => {
    const key = (id) => {
      const near = (towardsFocus.get(id) ?? []).filter((n) => rank.has(n));
      return near.length ? near.reduce((t, n) => t + rank.get(n), 0) / near.length : 0.5;
    };
    const ordered = ids
      .map((id) => ({ id, key: key(id) }))
      .sort((a, b) => a.key - b.key || String(a.id).localeCompare(String(b.id)))
      .map((e) => e.id);
    ordered.forEach((id, i) => rank.set(id, (i + 0.5) / ordered.length));
    return ordered;
  });
}

function arrange(focus, left, right, sizeOf, scale, maxRows) {
  const cell = (id) => {
    const { w, h, drop } = sizeOf(id);
    const grow = id === focus ? FOCUS.focusScale : 1;
    return {
      w: Math.max(FOCUS.shapeWidth, w * scale) * grow,
      top: FOCUS.shapeTop * grow,
      bottom: (drop + 8 + h * scale) * grow,
    };
  };
  const positions = new Map([[focus, { x: 0, y: 0 }]]);
  const own = cell(focus);
  const middle = (own.top - own.bottom) / 2; // columns are centred on the focused cell, not its shape
  const bounds = { minX: -own.w / 2, maxX: own.w / 2, minY: -own.bottom, maxY: own.top };

  for (const [side, columns] of [[-1, left], [1, right]]) {
    let edge = own.w / 2;
    for (const column of columns) {
      for (let start = 0, wrap = 0; start < column.length; start += maxRows, wrap++) {
        const ids = column.slice(start, start + maxRows);
        const cells = ids.map(cell);
        const width = Math.max(...cells.map((c) => c.w));
        const height =
          cells.reduce((t, c) => t + c.top + c.bottom, 0) + FOCUS.rowGap * (ids.length - 1);
        edge += wrap ? FOCUS.wrapGap : FOCUS.columnGap;
        const x = side * (edge + width / 2);
        let y = middle + height / 2;
        ids.forEach((id, i) => {
          positions.set(id, { x, y: y - cells[i].top });
          y -= cells[i].top + cells[i].bottom + FOCUS.rowGap;
        });
        edge += width;
        bounds.minX = Math.min(bounds.minX, side * edge);
        bounds.maxX = Math.max(bounds.maxX, side * edge);
        bounds.minY = Math.min(bounds.minY, middle - height / 2);
        bounds.maxY = Math.max(bounds.maxY, middle + height / 2);
      }
    }
  }
  return { positions, bounds };
}

/**
 * @param sizeOf   id -> { w, h, drop }: label block size and its distance below the shape centre
 * @param viewport { width, height }: free screen area in pixels
 * @returns positions relative to the focused course (0,0), y up; `ppu` is the pixels-per-world-unit
 *          to view them at; `center` is the point that should sit in the middle of the free area.
 */
export function layoutFocus(focus, incoming, outgoing, sizeOf, viewport) {
  const up = levelsFrom(focus, incoming, new Set());
  const down = levelsFrom(focus, outgoing, new Set(up.keys()));
  const left = columnsFor(up, outgoing, focus);
  const right = columnsFor(down, incoming, focus);
  const longest = Math.max(1, ...left.map((c) => c.length), ...right.map((c) => c.length));

  const scaleAt = (ppu) =>
    clamp(FOCUS.targetTextPx / (FOCUS.fontSize * ppu), 1, FOCUS.maxLabelScale);
  const minPpu = FOCUS.minTextPx / (FOCUS.fontSize * FOCUS.maxLabelScale);

  // largest zoom at which the group fits; `centred` requires it to be symmetric around the focus
  const solve = (centred) => {
    let best = null;
    for (let rows = 1; rows <= longest; rows++) {
      const fits = (ppu) => {
        const layout = arrange(focus, left, right, sizeOf, scaleAt(ppu), rows);
        const b = layout.bounds;
        const width = centred ? 2 * Math.max(-b.minX, b.maxX) : b.maxX - b.minX;
        return width * ppu <= viewport.width && (b.maxY - b.minY) * ppu <= viewport.height;
      };
      let lo = 0.001;
      let hi = FOCUS.maxPpu;
      if (fits(hi)) lo = hi;
      else
        for (let i = 0; i < 28; i++) {
          const mid = (lo + hi) / 2;
          if (fits(mid)) lo = mid;
          else hi = mid;
        }
      if (!best || lo > best.ppu + 1e-6) best = { ppu: lo, rows };
    }
    return best;
  };

  const textPx = (ppu) => FOCUS.fontSize * ppu * scaleAt(ppu);
  let centred = true;
  let best = solve(true);
  if (textPx(best.ppu) < FOCUS.centredTextPx) {
    centred = false;
    best = solve(false);
  }
  const overflow = best.ppu < minPpu;
  const ppu = Math.max(best.ppu, minPpu);
  const labelScale = scaleAt(ppu);
  const { positions, bounds } = arrange(focus, left, right, sizeOf, labelScale, best.rows);
  const center = {
    x: centred || overflow ? 0 : (bounds.minX + bounds.maxX) / 2,
    y: overflow ? 0 : (bounds.minY + bounds.maxY) / 2,
  };
  return { positions, bounds, center, ppu, labelScale, overflow };
}
