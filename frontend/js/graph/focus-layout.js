// Two layouts are used while a course is selected. 2D (layoutFocusColumns) and 3D (layoutFocusRings,
// at the bottom of this file) differ; layoutFocus() picks one by mode.
//
// Columns (2D):  the course sits in the middle, everything it depends on
// fans out in columns to the left, everything it unlocks in columns to the right. Cells are sized from
// the real label blocks, so no two labels in the group can overlap. Pure functions, no three.js.

const clamp = (value, min, max) => Math.min(max, Math.max(min, value));

export const FOCUS = {
    fontSize: 38, // must match NAME_FONT in three-renderer.js
    targetTextPx: 18, // preferred on-screen label text height
    minTextPx: 11, // never zoom out further than this; very large chains are panned instead
    centredTextPx: 13, // keep the clicked course dead center only while text stays at least this big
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
            .map((id) => ({id, key: key(id)}))
            .sort((a, b) => a.key - b.key || String(a.id).localeCompare(String(b.id)))
            .map((e) => e.id);
        ordered.forEach((id, i) => rank.set(id, (i + 0.5) / ordered.length));
        return ordered;
    });
}

function arrange(focus, left, right, sizeOf, scale, maxRows) {
    const cell = (id) => {
        const {w, h, drop} = sizeOf(id);
        const grow = id === focus ? FOCUS.focusScale : 1;
        return {
            w: Math.max(FOCUS.shapeWidth, w * scale) * grow,
            top: FOCUS.shapeTop * grow,
            bottom: (drop + 8 + h * scale) * grow,
        };
    };
    const positions = new Map([[focus, {x: 0, y: 0}]]);
    const own = cell(focus);
    const middle = (own.top - own.bottom) / 2; // columns are centred on the focused cell, not its shape
    const bounds = {minX: -own.w / 2, maxX: own.w / 2, minY: -own.bottom, maxY: own.top};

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
                    positions.set(id, {x, y: y - cells[i].top});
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
    return {positions, bounds};
}

/**
 * @param focus
 * @param incoming
 * @param outgoing
 * @param sizeOf   id -> { w, h, drop }: label block size and its distance below the shape centre
 * @param {{width: number, height: number}} viewport Free screen area in pixels.
 * @returns positions relative to the focused course (0,0), y up; `ppu` is the pixels-per-world-unit
 *          to view them at; `center` is the point that should sit in the middle of the free area.
 */
function layoutFocusColumns(focus, incoming, outgoing, sizeOf, viewport) {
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
            if (!best || lo > best.ppu + 1e-6) best = {ppu: lo, rows};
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
    const {positions, bounds} = arrange(focus, left, right, sizeOf, labelScale, best.rows);
    const center = focusCenter(bounds, centred, overflow);
    const bandOf = new Map();
    for (const [id, k] of up) bandOf.set(id, `u${k}`);
    for (const [id, k] of down) bandOf.set(id, `d${k}`);
    return {positions, bounds, center, ppu, labelScale, overflow, bandOf};
}


// ---- rings (3D) -----------------------------------------------------------------------------------
// The course sits in the middle and its chain spreads around it in rings, one band per prerequisite
// step. Prerequisites take an arc on the left, unlocked courses an arc on the right, each sized by how
// many there are, so a one-sided chain uses the full circle. Cells are sized from the real label
// blocks, so no two labels in the group can overlap.

export const FOCUS_RING = {
    ...FOCUS,
    shapeTop: 115,
    shapeWidth: 230,
    gapX: 44, // clear space between neighbouring cells
    gapY: 34,
    ringStep: 45, // how finely ring radii are searched
    levelStep: 150, // each prerequisite step starts at least this much further out
    samples: 360, // candidate positions per ring
    minArc: Math.PI / 2, // the smaller side never gets squeezed below this
};
const RING = FOCUS_RING;

/** How the full circle is shared between prerequisites (left) and unlocked courses (right). */
function arcs(upCount, downCount) {
    const full = 2 * Math.PI;
    let upSpan = (full * upCount) / Math.max(1, upCount + downCount);
    if (upCount && downCount) upSpan = clamp(upSpan, RING.minArc, full - RING.minArc);
    const downSpan = full - upSpan;
    return {
        up: {start: Math.PI - upSpan / 2, span: upSpan},
        down: {start: -downSpan / 2, span: downSpan},
    };
}

/** One side of the chain as bands, nearest first. Courses that lead further are spread evenly. */
function bandsFrom(level, outward) {
    const bands = [];
    for (const [id, k] of level) (bands[k - 1] ||= []).push(id);
    return bands.filter(Boolean).map((ids) => {
        const reach = (id) => (outward.get(id) ?? []).filter((n) => level.has(n)).length;
        const sorted = [...ids].sort((a, b) => String(a).localeCompare(String(b)));
        const hubs = sorted.filter(reach).sort((a, b) => reach(b) - reach(a));
        const rest = sorted.filter((id) => !reach(id));
        hubs.forEach((id, i) =>
            rest.splice(Math.floor(((i + 0.5) * (rest.length + 1)) / hubs.length), 0, id),
        );
        return {ids: rest, reach};
    });
}

const collides = (a, boxes, pad) =>
    boxes.some(
        (b) =>
            a.x0 < b.x1 + RING.gapX + pad &&
            b.x0 < a.x1 + RING.gapX + pad &&
            a.y0 < b.y1 + RING.gapY + pad &&
            b.y0 < a.y1 + RING.gapY + pad,
    );

/** Greedily seats up to `count` equal cells along an elliptical arc without touching anything. */
function seat(radius, stretch, arc, cell, placed, count, pad) {
    const seats = [];
    const boxes = [];
    const steps = Math.max(8, Math.round((RING.samples * arc.span) / (2 * Math.PI)));
    for (let i = 0; i < steps && seats.length < count; i++) {
        const t = arc.start + (arc.span * (i + 0.5)) / steps;
        const x = Math.cos(t) * radius * stretch;
        const y = Math.sin(t) * radius;
        const mid = y + (cell.top - cell.bottom) / 2; // the cell, not the shape, rides the ring
        const sy = y - (mid - y);
        const box = {
            x0: x - cell.w / 2,
            x1: x + cell.w / 2,
            y0: sy - cell.bottom,
            y1: sy + cell.top,
        };
        if (collides(box, placed, 0) || collides(box, boxes, pad)) continue;
        seats.push({x, y: sy, t, box});
        boxes.push(box);
    }
    return seats;
}

/** Same, but when the arc has room to spare the cells are spread out along all of it. */
function seatSpread(radius, stretch, arc, cell, placed, count) {
    let best = seat(radius, stretch, arc, cell, placed, count, 0);
    if (best.length < count) return best;
    let lo = 0;
    let hi = radius * (stretch + 1);
    for (let i = 0; i < 9; i++) {
        const pad = (lo + hi) / 2;
        const trial = seat(radius, stretch, arc, cell, placed, count, pad);
        if (trial.length === count) {
            best = trial;
            lo = pad;
        } else hi = pad;
    }
    return best;
}

function arrangeRings(focus, sides, sizeOf, scale, stretch) {
    const cell = (id) => {
        const {w, h, drop} = sizeOf(id);
        const grow = id === focus ? RING.focusScale : 1;
        return {
            w: Math.max(RING.shapeWidth, w * scale) * grow,
            top: RING.shapeTop * grow,
            bottom: (drop + 8 + h * scale) * grow,
        };
    };
    const own = cell(focus);
    const positions = new Map([[focus, {x: 0, y: 0}]]);
    const placed = [{x0: -own.w / 2, x1: own.w / 2, y0: -own.bottom, y1: own.top}];
    const angle = new Map();

    for (const {bands, arc, towardsFocus} of sides) {
        const centre = arc.start + arc.span / 2;
        // angle measured inside this arc, so averaging never wraps the wrong way round
        const within = (t) => Math.atan2(Math.sin(t - centre), Math.cos(t - centre));
        let radius = 0;
        bands.forEach(({ids, reach}, depth) => {
            const cells = ids.map(cell);
            const common = {
                w: Math.max(...cells.map((c) => c.w)),
                top: Math.max(...cells.map((c) => c.top)),
                bottom: Math.max(...cells.map((c) => c.bottom)),
            };
            // follow the neighbours one step nearer the focus; the first band keeps its own order
            const order = new Map(
                ids.map((id, i) => {
                    const near = (towardsFocus.get(id) ?? []).filter((n) => angle.has(n));
                    if (!depth || !near.length) return [id, arc.span * ((i + 0.5) / ids.length - 0.5)];
                    return [id, near.reduce((t, n) => t + within(angle.get(n)), 0) / near.length];
                }),
            );

            const seats = [];
            radius += depth ? RING.levelStep : RING.ringStep * 4;
            for (let ring = 0; seats.length < ids.length && ring < 600;) {
                const found = seatSpread(radius, stretch, arc, common, placed, ids.length - seats.length);
                if (found.length) {
                    for (const s of found) {
                        seats.push({...s, ring});
                        placed.push(s.box);
                    }
                    ring++;
                }
                if (seats.length < ids.length) radius += RING.ringStep;
            }

            // courses that lead further take the outer seats, next to what they unlock
            const outerFirst = [...seats].sort((a, b) => b.ring - a.ring);
            const byReach = [...ids].sort((a, b) => reach(b) - reach(a));
            const rings = new Map();
            byReach.forEach((id, i) => {
                const r = outerFirst[i].ring;
                if (!rings.has(r)) rings.set(r, []);
                rings.get(r).push(id);
            });
            for (const [r, members] of rings) {
                const free = seats
                    .filter((s) => s.ring === r)
                    .sort((a, b) => within(a.t) - within(b.t));
                members.sort((a, b) => order.get(a) - order.get(b));
                members.forEach((id, i) => {
                    positions.set(id, {x: free[i].x, y: free[i].y});
                    angle.set(id, free[i].t);
                });
            }
        });
    }

    const bounds = {
        minX: Math.min(...placed.map((b) => b.x0)),
        maxX: Math.max(...placed.map((b) => b.x1)),
        minY: Math.min(...placed.map((b) => b.y0)),
        maxY: Math.max(...placed.map((b) => b.y1)),
    };
    return {positions, bounds};
}

/**
 * Swaps courses of the same step between their seats while that shortens the arrows, which pulls
 * linked courses to the same side and removes most crossings. Seats (and so spacing) do not change.
 */
function untangle(positions, sides, incoming, outgoing) {
    const linked = (id) =>
        [...(incoming.get(id) ?? []), ...(outgoing.get(id) ?? [])].filter((n) => positions.has(n));
    const cost = (id, at, other) =>
        linked(id).reduce((total, n) => {
            if (n === other) return total; // the arrow between the swapped pair keeps its length
            const p = positions.get(n);
            return total + Math.hypot(p.x - at.x, p.y - at.y);
        }, 0);
    for (let pass = 0; pass < 8; pass++) {
        let changed = false;
        for (const {bands} of sides) {
            for (const {ids} of bands) {
                for (let i = 0; i < ids.length; i++) {
                    for (let j = i + 1; j < ids.length; j++) {
                        const a = positions.get(ids[i]);
                        const b = positions.get(ids[j]);
                        const now = cost(ids[i], a, ids[j]) + cost(ids[j], b, ids[i]);
                        const swapped = cost(ids[i], b, ids[j]) + cost(ids[j], a, ids[i]);
                        if (swapped < now - 1) {
                            positions.set(ids[i], b);
                            positions.set(ids[j], a);
                            changed = true;
                        }
                    }
                }
            }
        }
        if (!changed) break;
    }
}

/**
 * @param {string} focus
 * @param {Map<string, string[]>} incoming
 * @param {Map<string, string[]>} outgoing
 * @param {(id: string) => {w: number, h: number, drop: number}} sizeOf
 * @param {{width: number, height: number}} viewport
 */
function layoutFocusRings(focus, incoming, outgoing, sizeOf, viewport) {
    const up = levelsFrom(focus, incoming, new Set());
    const down = levelsFrom(focus, outgoing, new Set(up.keys()));
    const arc = arcs(up.size, down.size);
    const sides = [
        {bands: bandsFrom(up, incoming), arc: arc.up, towardsFocus: outgoing},
        {bands: bandsFrom(down, outgoing), arc: arc.down, towardsFocus: incoming},
    ];
    const aspect = viewport.width / Math.max(viewport.height, 1);

    const scaleAt = (ppu) =>
        clamp(RING.targetTextPx / (RING.fontSize * ppu), 1, RING.maxLabelScale);
    const textPx = (ppu) => RING.fontSize * ppu * scaleAt(ppu);
    const minPpu = RING.minTextPx / (RING.fontSize * RING.maxLabelScale);

    const sizeAt = (ppu, stretch, centred) => {
        const layout = arrangeRings(focus, sides, sizeOf, scaleAt(ppu), stretch);
        const b = layout.bounds;
        const width = centred ? 2 * Math.max(-b.minX, b.maxX) : b.maxX - b.minX;
        const height = centred ? 2 * Math.max(-b.minY, b.maxY) : b.maxY - b.minY;
        return {layout, room: Math.min(viewport.width / width, viewport.height / height)};
    };

    // largest zoom at which the group fits, trying flatter and rounder rings
    const solve = (centred) => {
        let best = null;
        for (const factor of [0.8, 1, 1.25]) {
            const stretch = clamp(aspect * factor, 0.5, 2.6);
            let lo = 0.02;
            let hi = RING.maxPpu;
            let found = null;
            for (let i = 0; i < 9; i++) {
                const mid = i ? (lo + hi) / 2 : hi;
                const trial = sizeAt(mid, stretch, centred);
                if (mid <= trial.room) {
                    lo = mid;
                    found = {ppu: mid, layout: trial.layout};
                    if (!i) break;
                } else hi = mid;
            }
            if (!found) found = {ppu: lo, layout: sizeAt(lo, stretch, centred).layout, tight: true};
            if (!best || found.ppu > best.ppu) best = found;
        }
        return best;
    };

    let centred = true;
    let best = solve(true);
    if (textPx(best.ppu) < RING.centredTextPx) {
        centred = false;
        best = solve(false);
    }
    const overflow = best.ppu < minPpu || !!best.tight;
    let {ppu, layout} = best;
    if (overflow) {
        ppu = Math.max(ppu, minPpu);
        layout = arrangeRings(focus, sides, sizeOf, scaleAt(ppu), clamp(aspect, 0.5, 2.6));
    }
    const {positions, bounds} = layout;
    untangle(positions, sides, incoming, outgoing);
    const center = focusCenter(bounds, centred, overflow);
    const bandOf = new Map();
    for (const [id, k] of up) bandOf.set(id, `u${k}`);
    for (const [id, k] of down) bandOf.set(id, `d${k}`);
    return {positions, bounds, center, ppu, labelScale: scaleAt(ppu), overflow, bandOf};
}

/**
 * @param {{minX: number, maxX: number, minY: number, maxY: number}} bounds
 * @param {boolean} centred
 * @param {boolean} overflow
 */
function focusCenter(bounds, centred, overflow) {
    return {
        x: centred || overflow ? 0 : (bounds.minX + bounds.maxX) / 2,
        y: overflow ? 0 : (bounds.minY + bounds.maxY) / 2,
    };
}

/** @param focus
 @param incoming
 @param outgoing
 @param sizeOf
 @param {{width: number, height: number}} viewport
 @param mode "2d" (columns, unchanged) or "3d" (rings). Same arguments and result shape either way. */
export function layoutFocus(focus, incoming, outgoing, sizeOf, viewport, mode = "2d") {
    return mode === "3d"
        ? layoutFocusRings(focus, incoming, outgoing, sizeOf, viewport)
        : layoutFocusColumns(focus, incoming, outgoing, sizeOf, viewport);
}
