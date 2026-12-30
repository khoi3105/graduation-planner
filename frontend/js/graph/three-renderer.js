import * as THREE from "../../vendor/three/three.module.js";
import {OrbitControls} from "../../vendor/three/OrbitControls.js";
import {REDUCED_MOTION, SHOW_CRITICAL} from "../config.js";
import {groupOf, shortName, statusOf} from "../model.js";
import {palette} from "../theme.js";
import {FOCUS, FOCUS_RING, layoutFocus} from "./focus-layout.js";
import {createGpuRenderer} from "./gpu.js";
import {layoutCategoriesFlow, prerequisiteDepths} from "./layout.js";

// ---- projector-scale tuning ------------------------------------------------------------------
const NODE_RADIUS = 80; // base size of every course shape (originally 48)
const GROUP_LABEL_PX = 64; // target on-screen height of a category title plate
const TITLE_MARGIN = 200; // room above a category circle for its title
const TEXT_SCALE = 3; // title canvases are drawn at 3x for sharp text on large screens
const NAME_TEXT_SCALE = 2; // name blocks (there are many: keep texture memory sane)
const EDGE_RADIUS = 4.5; // prerequisite line thickness
const EDGE_GAP = NODE_RADIUS * 1.32;
const FIT_PADDING = 1.03;
const FIT_PAD_PX = {top: 96, bottom: 130, side: 40}; // keeps titles clear of the top and the legend clear of the bottom
const SPREAD_3D = 1.08; // a little extra room between the category discs in 3D
// 3D overview: the discs stand on a gently curved wall, and inside each one every prerequisite step
// comes one level towards the viewer, so depth always means the same thing.
const DEPTH_STEP_3D = 140; // preferred distance between prerequisite levels
const DEPTH_RELIEF_MAX_3D = 520; // long chains are compressed to stay within this
const WALL_RADIUS_FACTOR = 0.95; // curve radius relative to the wall width (smaller = more curved)
const WALL_MIN_RADIUS = 3000;
const VIEW_AZIMUTH = 0.28; // default 3D viewing angle: depth shows, titles and discs stay readable
const VIEW_ELEVATION = 0.18;
const Y_AXIS = new THREE.Vector3(0, 1, 0);
const clamp = (value, min, max) => Math.min(max, Math.max(min, value));

// Course labels are wrapped text blocks (code + name), sized in world units like the old Cytoscape
// labels. Zoomed out they are enlarged toward NAME_TARGET_PX; overlapping ones are culled by priority
// instead of being squeezed into unreadable slivers.
const NAME_FONT = 38; // world units
const NAME_WRAP = 340; // widest line, world units
const NAME_LINES = 3; // longer names end in an ellipsis
const NAME_TARGET_PX = 22; // preferred on-screen text height when zoomed out
const NAME_MAX_BOOST = 3.4; // never enlarge a label more than this
const NAME_MIN_PX = 7; // below this a label is hidden instead of drawn as mush
const LABEL_CELL_FACTOR = 2.5; // a boosted label may be this many cell-widths wide at most

// Edges are a quiet background until a course is hovered or selected.
const EDGE_IDLE = 0.17;
const EDGE_IDLE_UNAVAILABLE = 0.3;
const EDGE_DIM = 0.04;

// Selection: the course and its whole chain move into a readable group in front of everything else.
const RELOCATE_MS = 600;
const RELOCATE_STAGGER_MS = 30; // per prerequisite step away from the clicked course
const FOCUS_PAD_PX = {top: 96, bottom: 130, side: 90}; // clear of the buttons, zoom HUD and action bar (2D)
const FOCUS_PAD_PX_3D = {top: 40, bottom: 110, side: 70}; // the ring layout needs the room (3D)
const FOCUS_LIFT = 600; // how far in front of the rest of the graph the group sits
const NODE_FADED = 0.07;
const GROUP_FADED = 0.3;
// Focus group in 3D: stays flat unless turning it sideways would really hide courses. That is
// decided once per selection, on the first camera rotation, and nothing moves again afterwards.
const SPATIAL_MIN_ANGLE = 0.05; // radians off the face-on axis that counts as a rotation
const SPATIAL_PROBE_ANGLE = 0.7; // the sideways view the flat group is judged from
const SPATIAL_MIN_HIDDEN = 1.2; // spread only if this many whole courses' worth would be covered
const FOCUS_EXPAND_STEP = 340; // base depth spacing (world units) when expanding off the plane
const INNER_FADED = 0.22; // inside a focus group: courses outside the inner-focused course's own chain
const INNER_EDGE_FADED = 0.12;

// Motion
const ARRIVE_MS = 850; // a shape flies from where it was (or its category centre) to its place
const ARRIVE_STAGGER_MS = 650; // first load: shapes arrive in prerequisite waves over this span
const REVEAL_MS = 450; // then edges and labels fade in
const FLOW_SPEED = 0.00042; // prerequisite "packets" per millisecond along highlighted edges
const easeOutCubic = (t) => 1 - (1 - t) ** 3;
const easeOutBack = (t) => 1 + 2.4 * (t - 1) ** 3 + 1.4 * (t - 1) ** 2;

// Bauhaus vocabulary: triangle = critical path, sphere/circle = scheduled, square = everything else.
// Distance from the shape's centre to its flat edge, in node radii (used to size outlines and labels).
const INRADIUS = {circle: 1, square: 0.875, triangle: 0.625};
const RING_INK = 0.17; // ink outline thickness, in node radii
const RING_PIN_BLUE = 0.34; // pinned: blue ring ends here ...
const RING_PIN_INK = 0.46; // ... and a second ink ring closes it

function themeVars() {
    const root = getComputedStyle(document.documentElement);
    const read = (name, fallback) =>
        root.getPropertyValue(name).trim() || fallback;
    return {
        ink: read("--ink", "#111111"),
        paper: read("--paper", "#ffffff"),
        font: getComputedStyle(document.body).fontFamily || "sans-serif",
        round: document.documentElement.dataset.theme === "regular",
    };
}

function groupTitle(groups, id) {
    const source = groups.labels ?? groups.names ?? groups.titles;
    let value;
    if (source instanceof Map) value = source.get(id);
    else if (Array.isArray(source)) value = source[groups.ids.indexOf(id)];
    else if (source) value = source[id];
    return String(value ?? id);
}

// One line of text, on a themed plate (ink border, square in Bauhaus / rounded in Regular) or plain.
function makeLabel(
    text,
    {
        color,
        background,
        border,
        font,
        round,
        width = 300,
        height = 80,
        weight = 800,
    },
) {
    const canvas = document.createElement("canvas");
    canvas.width = width * TEXT_SCALE;
    canvas.height = height * TEXT_SCALE;
    const context = canvas.getContext("2d");
    context.scale(TEXT_SCALE, TEXT_SCALE);
    const inset = 3;
    context.beginPath();
    if (round && context.roundRect)
        context.roundRect(
            inset,
            inset,
            width - 2 * inset,
            height - 2 * inset,
            height * 0.28,
        );
    else context.rect(inset, inset, width - 2 * inset, height - 2 * inset);
    context.fillStyle = background;
    context.fill();
    context.strokeStyle = border;
    context.lineWidth = 5;
    context.stroke();
    context.fillStyle = color;
    context.font = `${weight} ${Math.round(height * 0.58)}px ${font}`;
    context.textAlign = "center";
    context.textBaseline = "middle";
    context.fillText(String(text), width / 2, height / 2 + 2, width - 24);

    const texture = new THREE.CanvasTexture(canvas);
    texture.colorSpace = THREE.SRGBColorSpace;
    texture.anisotropy = 8;
    return texture;
}

function wrapLines(context, text, maxWidth, maxLines) {
    const words = String(text).split(/\s+/).filter(Boolean);
    const lines = [];
    let line = "";
    for (const word of words) {
        const test = line ? `${line} ${word}` : word;
        if (!line || context.measureText(test).width <= maxWidth) line = test;
        else {
            lines.push(line);
            line = word;
        }
    }
    if (line) lines.push(line);
    if (lines.length <= maxLines) return lines;
    const kept = lines.slice(0, maxLines);
    let last = kept[maxLines - 1];
    while (last.length > 1 && context.measureText(`${last}…`).width > maxWidth)
        last = last.slice(0, -1);
    kept[maxLines - 1] = `${last.trimEnd()}…`;
    return kept;
}

// Course code on the first line, the name wrapped underneath, on a translucent paper backing.
function makeNameBlock(code, name, {color, font, strike}) {
    const F = NAME_FONT;
    const pad = 9;
    const lineHeight = F * 1.16;
    const probe = document.createElement("canvas").getContext("2d");
    probe.font = `700 ${F}px ${font}`;
    const lines = wrapLines(probe, name, NAME_WRAP, NAME_LINES);
    const widest = Math.max(
        0,
        ...lines.map((line) => probe.measureText(line).width),
    );
    probe.font = `800 ${F * 0.92}px ${font}`;
    const codeWidth = probe.measureText(code).width;
    const w = Math.ceil(
        Math.min(NAME_WRAP, Math.max(widest, codeWidth)) + pad * 2,
    );
    const h = Math.ceil(lineHeight * (lines.length + 1) + pad * 2);

    const canvas = document.createElement("canvas");
    canvas.width = w * NAME_TEXT_SCALE;
    canvas.height = h * NAME_TEXT_SCALE;
    const context = canvas.getContext("2d");
    context.scale(NAME_TEXT_SCALE, NAME_TEXT_SCALE);
    context.fillStyle = "rgba(255, 255, 255, 0.92)";
    context.fillRect(0, 0, w, h);
    context.fillStyle = color;
    context.textAlign = "center";
    context.textBaseline = "middle";
    context.font = `800 ${F * 0.92}px ${font}`;
    context.fillText(code, w / 2, pad + lineHeight / 2 + 1, NAME_WRAP);
    context.font = `700 ${F}px ${font}`;
    lines.forEach((line, i) => {
        const y = pad + lineHeight * (i + 1.5) + 1;
        context.fillText(line, w / 2, y, NAME_WRAP);
        if (strike) {
            const tw = Math.min(context.measureText(line).width, NAME_WRAP);
            context.fillRect(w / 2 - tw / 2, y - 2, tw, 5);
        }
    });
    const texture = new THREE.CanvasTexture(canvas);
    texture.colorSpace = THREE.SRGBColorSpace;
    texture.anisotropy = 8;
    return {texture, w, h};
}

function measureText(text, font, size, weight = 800) {
    const context = document.createElement("canvas").getContext("2d");
    context.font = `${weight} ${size}px ${font}`;
    return context.measureText(text).width;
}

const KEY_PAN_PX_PER_S = 900; // screen pixels per second at normal speed
const KEY_ZOOM_PER_S = 3; // zoom multiplier per second while Q/E is held
const KEY_ALIASES = {
    KeyW: "up",
    ArrowUp: "up",
    KeyS: "down",
    ArrowDown: "down",
    KeyA: "left",
    ArrowLeft: "left",
    KeyD: "right",
    ArrowRight: "right",
    KeyE: "in",
    Equal: "in",
    NumpadAdd: "in",
    KeyQ: "out",
    Minus: "out",
    NumpadSubtract: "out",
};
const MOVE_KEYS = new Set(Object.values(KEY_ALIASES));

export class ThreeGraphRenderer {
    /**
     * @param {HTMLElement} host
     * @param {any} data
     * @param {any} groups
     * @param {any} options
     */
    constructor(host, data, groups, options) {
        const {mode = "2d", getPrefs, onSelect, onClear, renderer = /** @type {any} */ (null)} = options;
        this.host = host;
        this.groups = groups;
        this.mode = mode;
        this.getPrefs = getPrefs;
        this.onSelect = onSelect;
        this.onClear = onClear;
        const rendererOptions = /** @type {any} */ ({antialias: true, alpha: true});
        this.renderer = renderer || new THREE.WebGLRenderer(rendererOptions);
        this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
        this.renderer.setSize(host.clientWidth, host.clientHeight);
        this.renderer.outputColorSpace = THREE.SRGBColorSpace;
        this.renderer.domElement.setAttribute(
            "aria-label",
            "Interactive course prerequisite graph",
        );
        if (this.renderer.domElement instanceof Node) {
            this.host.replaceChildren(this.renderer.domElement);
        }

        this.scene = new THREE.Scene();
        this.camera = null;
        this.controls = null;
        this.nodeGroups = new Map();
        this.nodeMeshes = [];
        this.edgeObjects = [];
        this.incoming = new Map();
        this.outgoing = new Map();
        this.courseById = new Map();
        this.groupCenters = new Map();
        this.resources = new Set();
        this.labels = [];
        this.spheres = [];
        this.fitPoints = [];
        this.particles = [];
        this.destroyed = false;
        this.selected = null;
        this.innerSelected = null;
        this.hover = null;
        this.related = new Set();
        this.drag = null;
        this.plan = null; // focus layout of the selected course
        this.spatial = false; // focus group has opened into its 3D pose on a sideway POV
        this.orbiting = false; // the user is orbiting the camera right now
        this.steering = false; // the camera is being moved by us, not the user
        this.spatialDecided = false; // the flat-or-spread choice for this selection has been made
        this.baseTargets = null;
        this.spatialTargets = null;
        this.focusFrame = null;
        this.motion = null; // running relocation of nodes and camera
        this.homeView = null; // camera as it was before the first selection
        this.focusNormal = new THREE.Vector3(0, 0, 1);
        this.groupMaterials = [];
        this.fitDistance = 1;
        this.reveal = 1; // 0..1: edges and labels fade in once the shapes have arrived
        this.arrival = null; // running arrival animation, if any
        this.loopRaf = 0;
        this.resizeObserver = new ResizeObserver(() => this.#resize());
        this.resizeObserver.observe(host);

        const canvas = this.renderer.domElement;
        canvas.addEventListener("pointerdown", (event) => this.#pointerDown(event));
        canvas.addEventListener("pointermove", (event) => this.#pointerMove(event));
        canvas.addEventListener("pointerup", () => this.#pointerUp());
        canvas.addEventListener("pointercancel", () => this.#endDrag());
        canvas.addEventListener("pointerleave", () => this.#setHover(null));

        // keyboard: WASD / arrow keys move the view, Q / E (or - / +) zoom, Shift is faster
        this.keys = new Set();
        this.lastKeyTime = 0;
        this.onKeyDown = (event) => this.#keyDown(event);
        this.onKeyUp = (event) => {
            this.keys.delete(KEY_ALIASES[event.code] || event.code);
        };
        this.onBlur = () => this.keys.clear();
        window.addEventListener("keydown", this.onKeyDown);
        window.addEventListener("keyup", this.onKeyUp);
        window.addEventListener("blur", this.onBlur);

        this.update(data, {fit: true});
        // the theme font may arrive after the first build: redraw the label plates once it has
        document.fonts?.ready.then(() => {
            if (!this.destroyed && this.data) this.update(this.data);
        });
    }

    get activeId() {
        return this.innerSelected ?? this.selected;
    }

    /** Builds the renderer (WebGPU, its WebGL 2 fallback, or classic WebGL) and then the graph. */
    static async create(host, data, groups, options) {
        const {renderer, backend} = await createGpuRenderer();
        try {
            const graph = new ThreeGraphRenderer(host, data, groups, {
                ...options,
                renderer,
            });
            graph.backend = backend;
            host.dataset.backend = backend;
            return graph;
        } catch (error) {
            renderer.dispose?.();
            throw error;
        }
    }

    destroy() {
        this.destroyed = true;
        cancelAnimationFrame(this.loopRaf);
        window.removeEventListener("keydown", this.onKeyDown);
        window.removeEventListener("keyup", this.onKeyUp);
        window.removeEventListener("blur", this.onBlur);
        this.resizeObserver.disconnect();
        this.motion = null;
        this.controls?.dispose();
        this.renderer.dispose();
        this.#clearGraph();
        this.renderer.domElement.remove();
        this.nodeGroups.clear();
        this.nodeMeshes = [];
        this.edgeObjects = [];
    }

    update(data, {fit = false} = {}) {
        const prefs = this.getPrefs();
        // every course is kept, including the unavailable ones: they are drawn as grey squares
        this.data = {
            ...data,
            courses: data.courses.map((course) => {
                const status = statusOf(course);
                return {
                    ...course,
                    status,
                    pinned: status !== "failed" && course.id in prefs.pins,
                    excluded: status !== "failed" && prefs.excludes.has(course.id),
                };
            }),
        };
        this.courseById = new Map(
            this.data.courses.map((course) => [course.id, course]),
        );
        this.selected = this.courseById.has(this.selected) ? this.selected : null;
        this.innerSelected =
            this.selected && this.courseById.has(this.innerSelected)
                ? this.innerSelected
                : null;
        this.hover = this.courseById.has(this.hover) ? this.hover : null;
        const savedFrame = this.selected && !fit ? this.focusFrame : null;
        this.#buildGraph(this.data);
        if (!this.camera || fit) {
            this.homeView = null;
            this.#setMode(this.mode, true);
        }
        if (this.selected) {
            this.focusFrame = savedFrame;
            this.#relocate(this.selected, {keep: !fit, keepCamera: !fit});
        } else {
            if (this.homeView) this.#moveCamera(this.homeView);
            this.homeView = null;
            this.#applyFocus();
        }
        this.#startLoop();
    }

    setMode(mode) {
        if (mode !== "2d" && mode !== "3d") return;
        if (this.mode === mode && this.camera) return;
        this.mode = mode;
        this.motion = null;
        this.homeView = null;
        this.#buildGraph(this.data);
        this.spatial = false;
        this.baseTargets = null;
        this.spatialTargets = null;
        this.focusFrame = null;
        this.#setMode(mode, true);
        if (this.selected) this.#relocate(this.selected);
        this.#startLoop();
    }

    getCourse(id) {
        return this.courseById.get(id) ?? null;
    }

    select(id) {
        if (!this.courseById.has(id)) return;
        if (this.selected) {
            if (id === this.selected) {
                if (this.innerSelected) {
                    this.innerSelected = null;
                    this.#applyFocus();
                    return;
                }
                this.#relocate(id);
                return;
            }
        }
        // Clicking any other course, in the focus group or not, moves the focus to it.
        this.selected = id;
        this.innerSelected = null;
        this.#relocate(id);
    }

    clearSelection() {
        if (!this.selected) return;
        if (this.innerSelected) {
            this.innerSelected = null;
            this.#applyFocus();
            return;
        }
        this.selected = null;
        this.plan = null;
        this.spatial = false;
        this.baseTargets = null;
        this.spatialTargets = null;
        this.focusFrame = null;
        this.focusNormal.set(0, 0, 1);
        const targets = new Map(
            [...this.nodeGroups].map(([id, g]) => [id, g.userData.home]),
        );
        const view = this.homeView;
        this.homeView = null;
        this.#startMotion(targets, view);
    }

    focusOn(id) {
        this.select(id);
    }

    fit() {
        // with a selection, "fit" means the selected group
        if (this.selected) {
            this.#relocate(this.selected);
            return;
        }
        this.#releaseCamera(); // never freeze nodes that are still in flight
        if (!this.camera || !this.controls) return;
        // work out the fitted view, put the camera back, then glide there
        const from = this.#currentView();
        const frustum = () => (this.mode === "2d" ? this.camera.top - this.camera.bottom : 1);
        const before = frustum();
        this.#fitCamera();
        const view = this.#currentView();
        from.zoom *= frustum() / before; // same picture in the refitted 2D frustum
        this.#moveCamera(from);
        const targets = new Map(
            [...this.nodeGroups].map(([id, g]) => [id, g.userData.home]),
        );
        this.#startMotion(targets, view);
    }

    zoomBy(factor) {
        this.#releaseCamera();
        if (this.mode === "2d") {
            this.camera.zoom = clamp(this.camera.zoom * factor, 0.1, 8);
            this.camera.updateProjectionMatrix();
        } else {
            const offset = this.camera.position.clone().sub(this.controls.target);
            offset.multiplyScalar(1 / factor);
            const distance = clamp(offset.length(), 100, this.fitDistance * 8);
            offset.setLength(distance);
            this.camera.position.copy(this.controls.target).add(offset);
        }
        this.controls.update();
        this.#updateZoom();
        this.#render();
    }

    #keyDown(event) {
        if (this.destroyed || event.ctrlKey || event.metaKey || event.altKey)
            return;
        const t = event.target;
        if (
            t instanceof Element &&
            t.closest("input, textarea, select, [contenteditable]")
        )
            return;
        if (event.code === "Escape" && this.selected) {
            this.onClear();
            return;
        }
        const key = KEY_ALIASES[event.code] || event.code;
        if (!MOVE_KEYS.has(key)) return;
        event.preventDefault(); // arrows must not scroll the page
        this.shift = event.shiftKey;
        if (!this.keys.size) this.lastKeyTime = performance.now();
        this.keys.add(key);
        this.#startLoop();
    }

    // Held keys, applied once per frame so speed does not depend on the key-repeat rate.
    #applyKeys(now) {
        if (!this.keys.size) return false;
        const dt = Math.min(0.05, Math.max(0, (now - this.lastKeyTime) / 1000));
        this.lastKeyTime = now;
        const k = this.keys;
        const speed = KEY_PAN_PX_PER_S * (this.shift ? 2.5 : 1) * dt;
        const dx = (k.has("right") ? 1 : 0) - (k.has("left") ? 1 : 0);
        const dy = (k.has("up") ? 1 : 0) - (k.has("down") ? 1 : 0);
        const dz = (k.has("in") ? 1 : 0) - (k.has("out") ? 1 : 0);
        if (dx || dy) this.panByPixels(-dx * speed, dy * speed);
        if (dz)
            this.zoomBy(Math.pow(KEY_ZOOM_PER_S, dz * dt * (this.shift ? 2 : 1)));
        return true;
    }

    panByPixels(dx, dy) {
        if (!this.controls || !this.camera) return;
        this.#releaseCamera();
        const canvas = this.renderer.domElement;
        const scale =
            this.mode === "2d"
                ? (this.camera.top - this.camera.bottom) /
                (canvas.clientHeight * (this.camera.zoom || 1))
                : (this.camera.position.distanceTo(this.controls.target) *
                    2 *
                    Math.tan(THREE.MathUtils.degToRad(this.camera.fov / 2))) /
                canvas.clientHeight;
        const right = new THREE.Vector3().setFromMatrixColumn(
            this.camera.matrix,
            0,
        );
        const up = new THREE.Vector3().setFromMatrixColumn(this.camera.matrix, 1);
        const delta = right
            .multiplyScalar(-dx * scale)
            .add(up.multiplyScalar(dy * scale));
        this.controls.target.add(delta);
        this.camera.position.add(delta);
        this.controls.update();
        this.#render();
    }

    #track(resource) {
        this.resources.add(resource);
        return resource;
    }

    #clearGraph() {
        for (const resource of this.resources) resource.dispose();
        this.resources.clear();
        this.scene.clear();
        this.labels = [];
        this.spheres = [];
        this.fitPoints = [];
        this.particles = [];
        this.nodeGroups.clear();
        this.nodeMeshes = [];
        this.edgeObjects = [];
        this.groupCenters.clear();
        this.groupMaterials = [];
        this.plan = null;
        this.baseTargets = null;
        this.spatialTargets = null;
        this.focusFrame = null;
        this.focusNormal.set(0, 0, 1);
    }

    #buildGraph(data) {
        // remember where every shape is, so a rebuild (new plan, 2D <-> 3D) glides instead of jumping
        const previous = new Map(
            [...this.nodeGroups].map(([id, group]) => [id, group.position.clone()]),
        );
        this.#clearGraph();

        const depths = prerequisiteDepths(data.courses, data.edges);
        const aspect = Math.max(
            0.8,
            (this.host.clientWidth || 16) / Math.max(this.host.clientHeight || 9, 1),
        );
        const {positions, groups, bounds} = layoutCategoriesFlow(
            data.courses,
            data.edges,
            this.groups.ids,
            {
                aspect: aspect * 0.92,
                depths,
                titleMargin: TITLE_MARGIN,
            },
        );
        this.depths = depths;
        const zMap = new Map();
        if (this.mode === "3d")
            this.#layout3d(data, groups, positions, depths, zMap);
        const zOf = (id) => (this.mode === "3d" ? (zMap.get(id) ?? 0) : 0);
        this.positions = positions;
        this.groupLayout = groups;
        this.edges = data.edges;
        this.bounds2d = bounds;
        this.incoming = new Map(data.courses.map((course) => [course.id, []]));
        this.outgoing = new Map(data.courses.map((course) => [course.id, []]));
        for (const edge of data.edges) {
            this.outgoing.get(edge.source)?.push(edge.target);
            this.incoming.get(edge.target)?.push(edge.source);
        }

        this.#buildShapeGeometry();
        this.arrowGeometry = this.#track(new THREE.ConeGeometry(25, 66, 12));
        this.particleGeometry = this.#track(new THREE.SphereGeometry(13, 14, 10));
        this.particleMaterial = this.#track(
            new THREE.MeshBasicMaterial({
                color: themeVars().ink,
                transparent: true,
            }),
        );
        this.#buildGroups(groups);
        this.#buildEdges(data.edges, zOf);
        this.#buildNodes(data.courses, zOf);
        this.#planArrival(previous);
        this.#applyFocus(false);
    }

    // Shared solids, one per Bauhaus shape: sphere, square block, triangular prism.
    // Seen face-on (2D) they read as circle / square / triangle; in 3D they are real solids.
    #buildShapeGeometry() {
        const R = NODE_RADIUS;
        const depth = R * 1.1;
        const c = R * 1.25;
        const k = c * Math.sin(Math.PI / 3);
        const triangle = new THREE.Shape();
        triangle.moveTo(0, c);
        triangle.lineTo(-k, -c / 2);
        triangle.lineTo(k, -c / 2);
        triangle.closePath();
        /** @type {THREE.ExtrudeGeometry~Options} */
        const extrusionOptions = /** @type {any} */ ({depth, bevelEnabled: false});
        const prism = new THREE.ExtrudeGeometry(
            triangle,
            /** @type {any} */ (extrusionOptions),
        );
        /** @type {any} */ (prism).translate(0, 0, -depth / 2);

        this.shapeGeometry = {
            circle: this.#track(new THREE.SphereGeometry(R, 36, 24)),
            square: this.#track(new THREE.BoxGeometry(R * 1.75, R * 1.75, depth)),
            triangle: this.#track(prism),
        };
        this.shapeEdges = {
            square: this.#track(new THREE.EdgesGeometry(this.shapeGeometry.square)),
            triangle: this.#track(
                new THREE.EdgesGeometry(this.shapeGeometry.triangle),
            ),
        };
    }

    // 3D: stand the category discs on a gently curved wall facing the viewer. Courses keep their
    // non-overlapping 2D places on the disc and rise from it by prerequisite level.
    #layout3d(data, groups, positions, depths, zMap) {
        const all = [...groups.values()];
        if (!all.length) return;
        const minX = Math.min(...all.map((g) => g.x - g.radius));
        const maxX = Math.max(...all.map((g) => g.x + g.radius));
        const cx = (minX + maxX) / 2;
        const cy = all.reduce((sum, g) => sum + g.y, 0) / all.length;
        const wall = Math.max(WALL_MIN_RADIUS, (maxX - minX) * SPREAD_3D * WALL_RADIUS_FACTOR);

        for (const [id, g] of groups) {
            const members = data.courses.filter(
                (course) => groupOf(course) === id && positions.has(course.id),
            );
            /** @type {number[]} */
            const levels = members.map((course) => Number(depths.get(course.id) ?? 0));
            const low = levels.length ? Math.min(...levels) : 0;
            const span = levels.length ? Math.max(...levels) - low : 0;
            const step = span ? Math.min(DEPTH_STEP_3D, DEPTH_RELIEF_MAX_3D / span) : 0;

            const yaw = ((g.x - cx) * SPREAD_3D) / wall; // arc length is kept, so spacing is too
            const x = cx + wall * Math.sin(yaw);
            const z = wall * (1 - Math.cos(yaw));
            const y = cy + (g.y - cy) * SPREAD_3D;
            // local (across, out) of a disc turned to face the axis of the wall
            const cos = Math.cos(yaw);
            const sin = Math.sin(yaw);

            members.forEach((course, i) => {
                const p = positions.get(course.id);
                const across = p.x - g.x;
                const out = (levels[i] - low - span / 2) * step;
                zMap.set(course.id, z + across * sin + out * cos);
                p.x = x + across * cos - out * sin;
                p.y += y - g.y;
            });
            Object.assign(g, {
                x,
                y,
                z,
                yaw,
                back: (span / 2) * step + NODE_RADIUS * 1.3, // the disc sits behind its lowest course
            });
        }
    }

    #buildGroups(groups) {
        const colors = palette().groups;
        const theme = themeVars();
        const is3d = this.mode === "3d";
        for (const [groupId, group] of groups) {
            const color = colors[this.groups.ids.indexOf(groupId) % colors.length];
            const yaw = group.yaw ?? 0;
            const normal = new THREE.Vector3(-Math.sin(yaw), 0, Math.cos(yaw));
            const across = new THREE.Vector3(Math.cos(yaw), 0, Math.sin(yaw));
            const centre = new THREE.Vector3(group.x, group.y, group.z ?? 0);
            this.groupCenters.set(groupId, centre.clone());
            const disc = centre.clone().addScaledVector(normal, -(group.back ?? 0));

            const addFlat = (geometry, opacity, order, lift) => {
                const material = this.#track(
                    new THREE.MeshBasicMaterial({
                        color,
                        transparent: true,
                        opacity,
                        side: THREE.DoubleSide,
                        depthWrite: false,
                    }),
                );
                const mesh = new THREE.Mesh(this.#track(geometry), material);
                mesh.renderOrder = order;
                mesh.position.copy(disc).addScaledVector(normal, lift);
                mesh.rotation.y = -yaw;
                this.groupMaterials.push({mat: material, base: opacity});
                this.scene.add(mesh);
            };
            addFlat(new THREE.CircleGeometry(group.radius, 64), 0.1, -2, -2);
            // a solid coloured rim makes each category read as one Bauhaus disc
            addFlat(new THREE.RingGeometry(group.radius - 14, group.radius, 96), 1, -1, -1);

            if (is3d) {
                this.spheres.push({x: disc.x, y: disc.y, z: disc.z, r: group.radius});
                // what the opening view must show: the rim and the title above it
                for (let i = 0; i < 24; i++) {
                    const a = (i / 24) * Math.PI * 2;
                    const point = disc.clone().addScaledVector(across, Math.cos(a) * group.radius);
                    point.y += Math.sin(a) * group.radius;
                    this.fitPoints.push(point);
                }
                this.fitPoints.push(
                    disc.clone().addScaledVector(Y_AXIS, group.radius + TITLE_MARGIN * 0.5),
                );
            }

            // category title: an ink plate sized to its text, sitting on the top edge of the disc / sphere
            const title = groupTitle(this.groups, groupId)
                .replace(/_/g, " ")
                .toUpperCase();
            const titleWidth = Math.ceil(
                Math.min(1500, Math.max(260, measureText(title, theme.font, 54) + 80)),
            );
            const sprite = this.#makeSprite(title, {
                color: theme.paper,
                background: theme.ink,
                border: theme.ink,
                font: theme.font,
                round: theme.round,
                width: titleWidth,
                height: 90,
                weight: 800,
            });
            sprite.renderOrder = 6;
            this.scene.add(sprite);
            this.labels.push({
                sprite,
                kind: "group",
                w: titleWidth / 2,
                h: 45,
                target: GROUP_LABEL_PX,
                cap: (group.radius * 2) / (titleWidth / 2),
                anchor: disc.clone().addScaledVector(Y_AXIS, group.radius),
            });
        }
    }

    #buildEdges(edges, zOf) {
        const rootStyle = getComputedStyle(document.documentElement);
        const edgeColor = rootStyle.getPropertyValue("--ink").trim() || "#111111";
        const unavailableColor = palette().status.unavailable;
        for (let index = 0; index < edges.length; index++) {
            const edge = edges[index];
            const start = this.positions.get(edge.source);
            const end = this.positions.get(edge.target);
            if (!start || !end) continue;
            const sourceCourse = this.courseById.get(edge.source);
            const targetCourse = this.courseById.get(edge.target);
            if (!sourceCourse || !targetCourse) continue;
            const touchesUnavailable =
                statusOf(sourceCourse) === "unavailable" ||
                statusOf(targetCourse) === "unavailable";
            const color = touchesUnavailable ? unavailableColor : edgeColor;
            const crossGroup = groupOf(sourceCourse) !== groupOf(targetCourse);
            const opacity =
                (touchesUnavailable ? EDGE_IDLE_UNAVAILABLE : EDGE_IDLE) *
                (crossGroup ? 0.55 : 1);
            const arrowOpacity = Math.min(1, opacity + 0.12);

            const curve = /** @type {any} */ (this.#edgeCurve(
                new THREE.Vector3(start.x, start.y, zOf(edge.source)),
                new THREE.Vector3(end.x, end.y, zOf(edge.target)),
                index,
                false,
            ));
            const geometry = this.#track(
                new THREE.TubeGeometry(/** @type {any} */ (curve), 20, EDGE_RADIUS, 6, false),
            );
            const lineMaterial = this.#track(
                new THREE.MeshBasicMaterial({
                    color,
                    transparent: true,
                    opacity,
                    depthWrite: false,
                }),
            );
            const arrowMaterial = this.#track(
                new THREE.MeshBasicMaterial({
                    color,
                    transparent: true,
                    opacity: arrowOpacity,
                    depthWrite: false,
                }),
            );
            const line = new THREE.Mesh(geometry, lineMaterial);
            const arrow = new THREE.Mesh(
                this.arrowGeometry,
                arrowMaterial,
            );
            this.#placeArrow(arrow, curve);
            this.scene.add(line, arrow);
            this.edgeObjects.push({
                source: edge.source,
                target: edge.target,
                index,
                line,
                arrow,
                lineMaterial,
                arrowMaterial,
                curve,
                color,
                opacity,
                arrowOpacity,
            });
        }
    }

    /**
     * @param {THREE.Vector3} startPoint
     * @param {THREE.Vector3} endPoint
     * @param {number} index
     * @param {boolean} focused
     */
    #edgeCurve(startPoint, endPoint, index, focused) {
        /** @type {THREE.Vector3} */
        const direction = endPoint.clone().sub(startPoint);
        if (direction.lengthSq() < 1) direction.set(1, 0, 0);
        direction.normalize();
        /** @type {THREE.Vector3} */
        const from = startPoint.clone().addScaledVector(direction, EDGE_GAP);
        /** @type {THREE.Vector3} */
        const to = endPoint.clone().addScaledVector(direction, -EDGE_GAP);
        // long links arc a little more, so a bundle fans out instead of stacking on one line
        const length = from.distanceTo(to);
        const offset = focused
            ? ((index % 5) - 2) * 14
            : ((index % 5) - 2) * 18 +
            Math.sign((index % 2) - 0.5) * Math.min(260, length * 0.06);
        /** @type {THREE.Vector3} */
        const control = from.clone().add(to).multiplyScalar(0.5);
        /** @type {THREE.Vector3} */
        const side = new THREE.Vector3().crossVectors(this.focusNormal, direction);
        if (side.lengthSq() > 1e-6) control.addScaledVector(side.normalize(), offset);
        return new THREE.QuadraticBezierCurve3(from, control, to);
    }

    #placeArrow(arrow, curve) {
        /** @type {THREE.Vector3} */
        const tangent = /** @type {any} */ (curve.getTangentAt(0.97).normalize());
        arrow.position.copy(curve.getPointAt(0.97));
        arrow.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), tangent);
    }

    // Reshape the edges touching `ids` in place, following wherever their nodes are right now.
    #refreshEdges(ids) {
        for (const edge of this.edgeObjects) {
            if (!ids.has(edge.source) && !ids.has(edge.target)) continue;
            if (this.selected && (!this.related.has(edge.source) || !this.related.has(edge.target))) continue;
            const a = this.nodeGroups.get(edge.source);
            const b = this.nodeGroups.get(edge.target);
            if (!a || !b) continue;
            const focused =
                !!this.plan?.positions.has(edge.source) &&
                this.plan.positions.has(edge.target);
            edge.curve = /** @type {any} */ (this.#edgeCurve(a.position, b.position, edge.index, focused));
            const next = new THREE.TubeGeometry(
                /** @type {any} */ (edge.curve),
                20,
                EDGE_RADIUS,
                6,
                false,
            );
            for (const name of ["position", "normal"]) {
                const attribute = edge.line.geometry.attributes[name];
                attribute.copyArray(next.attributes[name].array);
                attribute.needsUpdate = true;
            }
            next.dispose();
            edge.line.geometry.boundingSphere = null; // recomputed for culling
            this.#placeArrow(edge.arrow, edge.curve);
        }
    }

    // Triangle = critical path, sphere = scheduled, square = the rest. Unavailable courses stay
    // visible as solid grey squares.
    #shapeKind(course, status) {
        if (status === "unavailable") return "square";
        if (status === "failed") return "square";
        if (SHOW_CRITICAL && course.critical && status !== "passed") return "triangle";
        if (status === "scheduled") return "circle";
        return "square";
    }

    #buildNodes(courses, zOf) {
        const colors = palette().groups;
        const statusColors = palette().status;
        const theme = themeVars();
        const pinColor = colors[0];
        const R = NODE_RADIUS;

        for (const course of courses) {
            const point = this.positions.get(course.id);
            if (!point) continue;
            const status = statusOf(course);
            const kind = this.#shapeKind(course, status);
            const unavailable = status === "unavailable";

            let fill = statusColors[status] ?? theme.paper;
            if (status === "unselected") fill = theme.paper;
            if (kind === "triangle") fill = statusColors.critical;
            const outline = course.excluded
                ? statusColors.critical
                : unavailable
                    ? statusColors.unavailable
                    : theme.ink;
            const base = course.excluded ? 0.4 : 1;

            const group = new THREE.Group();
            group.position.set(point.x, point.y, zOf(course.id));
            group.userData.courseId = course.id;
            group.userData.pop = 1;
            group.userData.focusScale = 1;
            group.userData.focusTarget = 1;
            group.userData.alpha = 1;
            group.userData.alphaTarget = 1;
            group.userData.home = group.position.clone();
            const mats = [];
            const material = (color, side) => {
                const mat = this.#track(
                    new THREE.MeshBasicMaterial({
                        color,
                        transparent: true,
                        opacity: base,
                        side,
                    }),
                );
                mats.push({mat, base});
                return mat;
            };
            const scaleFor = (thickness) =>
                1 + (thickness * R) / (INRADIUS[kind] * R);
            const addShell = (color, thickness, order) => {
                const shell = new THREE.Mesh(
                    this.shapeGeometry[kind],
                    material(color, THREE.BackSide),
                );
                shell.scale.setScalar(scaleFor(thickness));
                shell.renderOrder = order;
                group.add(shell);
            };

            // outline rings, outermost first (pinned courses get a blue ring wrapped in a second ink ring)
            if (course.pinned) {
                addShell(theme.ink, RING_PIN_INK, 0);
                addShell(pinColor, RING_PIN_BLUE, 1);
            }
            addShell(outline, RING_INK, 2);

            const mesh = new THREE.Mesh(
                this.shapeGeometry[kind],
                material(fill, THREE.FrontSide),
            );
            mesh.userData.courseId = course.id;
            mesh.renderOrder = 3;
            group.add(mesh);
            this.nodeMeshes.push(mesh);

            if (this.mode === "3d" && this.shapeEdges[kind]) {
                const edgeMat = this.#track(
                    new THREE.LineBasicMaterial({
                        color: outline,
                        transparent: true,
                        opacity: base,
                    }),
                );
                mats.push({mat: edgeMat, base});
                const lines = new THREE.LineSegments(this.shapeEdges[kind], edgeMat);
                lines.renderOrder = 4;
                group.add(lines);
            }
            group.userData.mats = mats;

            // course label: code + wrapped name, like the old Cytoscape labels (grey when unavailable)
            const bottom = INRADIUS[kind];
            const ring = course.pinned ? RING_PIN_INK : RING_INK;
            const textTone = unavailable ? statusColors.unavailable : theme.ink;
            const block = makeNameBlock(course.display_id || course.id, shortName(course.name), {
                color: textTone,
                font: theme.font,
                strike: course.excluded,
            });
            const nameLabel = this.#spriteFromTexture(this.#track(block.texture));
            nameLabel.renderOrder = 5;
            group.add(nameLabel);
            const rank = {scheduled: 50, failed: 40, passed: 30}[status] ?? 10;
            this.labels.push({
                sprite: nameLabel,
                kind: "name",
                w: block.w,
                h: block.h,
                drop: (bottom + ring) * R,
                courseId: course.id,
                rank: rank + (kind === "triangle" ? 40 : 0) + (course.pinned ? 45 : 0),
            });
            this.nodeGroups.set(course.id, group);
            this.scene.add(group);
        }
    }

    #makeSprite(text, options) {
        return this.#spriteFromTexture(this.#track(makeLabel(text, options)));
    }

    // Labels sit on top of everything, never sliced by a shape or disc; #updateLabels resolves collisions.
    #spriteFromTexture(texture) {
        const material = this.#track(
            new THREE.SpriteMaterial({
                map: texture,
                transparent: true,
                depthWrite: false,
                depthTest: false,
            }),
        );
        return new THREE.Sprite(material);
    }

    // ---- motion ----------------------------------------------------------------------------------

    // Shapes that are new or have moved fly to their place; edges and labels fade in once they land.
    #planArrival(previous) {
        this.arrival = null;
        this.reveal = 1;
        if (REDUCED_MOTION) return;
        const firstBuild = previous.size === 0;
        let latest = 0;
        let index = 0;
        for (const [id, group] of this.nodeGroups) {
            index++;
            const u = group.userData;
            const to = group.position.clone();
            const before = previous.get(id);
            const isNew = !before;
            if (before && before.distanceToSquared(to) < 4) continue;
            const course = this.courseById.get(id);
            const from =
                before ?? this.groupCenters.get(groupOf(course))?.clone() ?? to.clone();
            const depth = this.depths?.get(id) ?? 0;
            const delay = firstBuild
                ? Math.min(ARRIVE_STAGGER_MS, depth * 110 + (index % 9) * 22)
                : (index % 6) * 18;
            u.tween = {from, to, delay, isNew};
            u.pop = isNew ? 0.001 : 1;
            group.position.copy(from);
            group.scale.setScalar(Math.max(0.001, u.pop));
            latest = Math.max(latest, delay + ARRIVE_MS);
        }
        if (latest > 0) {
            this.arrival = {start: performance.now(), revealAt: latest * 0.8};
            this.reveal = 0;
        }
    }

    #startLoop() {
        if (this.loopRaf || this.destroyed) return;
        this.loopRaf = requestAnimationFrame(() => this.#tick());
    }

    // One animation frame: arrival, hover/selection easing, flowing packets. It re-arms itself only while
    // something is still moving, so an idle graph costs nothing.
    #tick() {
        this.loopRaf = 0;
        if (this.destroyed || !this.camera) return;
        const now = performance.now();
        let active = false;
        let relight = false;

        if (this.arrival) {
            const {start, revealAt} = this.arrival;
            let pending = false;
            for (const group of this.nodeGroups.values()) {
                const u = group.userData;
                const tween = u.tween;
                if (!tween) continue;
                const p = clamp((now - start - tween.delay) / ARRIVE_MS, 0, 1);
                group.position.lerpVectors(tween.from, tween.to, easeOutCubic(p));
                u.pop = tween.isNew ? Math.max(0.001, easeOutBack(p)) : 1;
                if (p >= 1) {
                    group.position.copy(tween.to);
                    u.pop = 1;
                    u.tween = null;
                } else pending = true;
            }
            const reveal = clamp((now - start - revealAt) / REVEAL_MS, 0, 1);
            if (reveal !== this.reveal) {
                this.reveal = reveal;
                relight = true;
            }
            if (pending || reveal < 1) active = true;
            else this.arrival = null;
        }

        for (const group of this.nodeGroups.values()) {
            const u = group.userData;
            const diff = u.focusTarget - u.focusScale;
            if (Math.abs(diff) > 0.002) {
                u.focusScale += diff * 0.3;
                active = true;
            } else u.focusScale = u.focusTarget;
            group.scale.setScalar(Math.max(0.001, u.pop * u.focusScale));
            const fade = u.alphaTarget - u.alpha;
            if (Math.abs(fade) > 0.004) {
                u.alpha += fade * 0.18;
                active = true;
            } else u.alpha = u.alphaTarget;
            this.#paintNode(group);
        }
        const groupAlpha = this.selected ? GROUP_FADED : 1;
        for (const entry of this.groupMaterials) {
            const fade = entry.base * groupAlpha - entry.mat.opacity;
            if (Math.abs(fade) > 0.002) {
                entry.mat.opacity += fade * 0.18;
                active = true;
            } else entry.mat.opacity = entry.base * groupAlpha;
        }

        if (this.#stepMotion(now)) active = true;

        if (this.particles.length) {
            for (const particle of this.particles) {
                const t = (now * FLOW_SPEED + particle.phase) % 1;
                particle.mesh.position.copy(particle.edge.curve.getPointAt(t));
                particle.mesh.scale.setScalar(0.6 + 0.8 * Math.sin(Math.PI * t));
            }
            active = true;
        }

        if (this.#applyKeys(now)) active = true;
        if (relight) this.#applyFocus(false);
        this.#render();
        if (active) this.#startLoop();
    }

    // ---- relocation ------------------------------------------------------------------------------

    // Move the selected course and its whole chain into the focus layout, and centre the camera on it.
    // `keep`: stay in the current focus frame/pose (on data update or resize); `keepCamera`: leave camera alone.
    #relocate(id, {keep = false, keepCamera = false} = {}) {
        if (!this.camera || !this.controls || !this.nodeGroups.has(id)) return;
        this.spatial = keep && this.spatial;
        this.spatialDecided = keep && this.spatialDecided;
        this.homeView ||= this.#currentView();
        const canvas = this.renderer.domElement;
        const width = Math.max(canvas.clientWidth, 1);
        const height = Math.max(canvas.clientHeight, 1);
        const sizes = new Map(
            this.labels
                .filter((l) => l.kind === "name")
                .map((l) => [l.courseId, l]),
        );
        this.labelByCourse = sizes;
        const pad = this.mode === "3d" ? FOCUS_PAD_PX_3D : FOCUS_PAD_PX;
        const plan = layoutFocus(
            id,
            this.incoming,
            this.outgoing,
            (node) => sizes.get(node) ?? {w: 300, h: 110, drop: NODE_RADIUS},
            {
                width: Math.max(width - 2 * pad.side, width * 0.6),
                height: Math.max(height - pad.top - pad.bottom, height * 0.5),
            },
            this.mode,
        );
        this.plan = plan;

        // The group faces the viewer, in front of every other object, so nothing can cover it.
        const is3d = this.mode === "3d";
        let normal, right, up, baseOrigin;
        if (keep && this.focusFrame) {
            ({normal, right, up, baseOrigin} = this.focusFrame);
            this.focusNormal.copy(normal);
        } else {
            normal = is3d
                ? this.camera.position.clone().sub(this.controls.target).normalize()
                : new THREE.Vector3(0, 0, 1);
            const quaternion = is3d
                ? this.camera.quaternion.clone()
                : new THREE.Quaternion();
            right = new THREE.Vector3(1, 0, 0).applyQuaternion(quaternion);
            up = new THREE.Vector3(0, 1, 0).applyQuaternion(quaternion);
            this.focusNormal.copy(normal);

            const home = this.nodeGroups.get(id).userData.home;
            baseOrigin = home.clone();
            if (is3d && this.spheres.length) {
                const middle = new THREE.Vector3();
                for (const s of this.spheres) middle.add(new THREE.Vector3(s.x, s.y, s.z));
                middle.multiplyScalar(1 / this.spheres.length);
                const front = Math.max(
                    ...this.spheres.map(
                        (s) => new THREE.Vector3(s.x, s.y, s.z).sub(middle).dot(normal) + s.r,
                    ),
                );
                baseOrigin.copy(middle).addScaledVector(normal, front + FOCUS_LIFT);
            } else baseOrigin.z = FOCUS_LIFT;
        }

        const origin = baseOrigin.clone();
        const place = (p) =>
            origin.clone().addScaledVector(right, p.x).addScaledVector(up, p.y);
        // Camera distance at which the group fills the free area (perspective only).
        const distance = is3d
            ? height /
            (2 * plan.ppu * Math.tan(THREE.MathUtils.degToRad(this.camera.fov / 2)))
            : 0;

        const targets = new Map();
        for (const [node, group] of this.nodeGroups) {
            const p = plan.positions.get(node);
            targets.set(node, p ? place(p) : group.userData.home);
        }
        this.baseTargets = targets;
        this.focusFrame = {normal, right, up, baseOrigin, origin: origin.clone(), distance};

        // centre the group in the area left free by the on-screen controls
        const target = place(plan.center).addScaledVector(
            up,
            (pad.top - pad.bottom) / 2 / plan.ppu,
        );
        this.focusFrame.target = target;
        let view;
        if (is3d) {
            view = {
                target,
                position: target.clone().addScaledVector(normal, distance),
                zoom: 1,
            };
        } else {
            view = {
                target,
                position: new THREE.Vector3(target.x, target.y, 10000),
                zoom: (plan.ppu * (this.camera.top - this.camera.bottom)) / height,
            };
        }
        if (keep && this.spatial && is3d && plan.bandOf.size) {
            this.spatialTargets = this.#buildSpatialTargets(this.camera);
            this.#startMotion(this.spatialTargets, null);
        } else {
            this.spatial = false;
            this.spatialTargets = null;
            this.#startMotion(targets, keepCamera ? null : view);
        }
    }

    // Screen-space boxes (shape + label) for every node in the active focus group from `camera`.
    #focusScreenBoxes(posMap, camera) {
        if (!this.plan) return {boxes: [], behind: new Set()};
        const canvas = this.renderer.domElement;
        const width = Math.max(canvas.clientWidth, 1);
        const height = Math.max(canvas.clientHeight, 1);
        camera.updateMatrixWorld(true);
        const tanHalfFov = Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
        const v = new THREE.Vector3();
        const labelWorld = new THREE.Vector3();
        const boxes = [];
        const behind = new Set();

        for (const id of this.plan.positions.keys()) {
            const pos = posMap.get(id);
            if (!pos) continue;
            v.copy(pos).applyMatrix4(camera.matrixWorldInverse);
            const depth = -v.z;
            if (depth <= 1) {
                behind.add(id);
                continue;
            }
            const ppu = height / (2 * depth * tanHalfFov);
            const grow = id === this.selected ? FOCUS.focusScale : 1;

            v.copy(pos).project(camera);
            const sx = (v.x * 0.5 + 0.5) * width;
            const sy = (-v.y * 0.5 + 0.5) * height;
            const shapeHalf = (FOCUS_RING.shapeWidth / 2) * grow * ppu; // only used in 3D
            let x0 = sx - shapeHalf;
            let x1 = sx + shapeHalf;
            let y0 = sy - shapeHalf;
            let y1 = sy + shapeHalf;

            const info = this.labelByCourse?.get(id);
            if (info) {
                const cap = this.plan.labelScale ?? 1;
                const s = clamp(FOCUS.targetTextPx / (NAME_FONT * ppu), 1, Math.max(1, cap));
                const lw = info.w * s * grow * ppu;
                const lh = info.h * s * grow * ppu;
                const offsetY = (info.drop + 8 + (info.h * s) / 2) * grow;
                labelWorld.set(pos.x, pos.y - offsetY, pos.z).project(camera);
                const lx = (labelWorld.x * 0.5 + 0.5) * width;
                const ly = (-labelWorld.y * 0.5 + 0.5) * height;
                x0 = Math.min(x0, lx - lw / 2);
                x1 = Math.max(x1, lx + lw / 2);
                y0 = Math.min(y0, ly - lh / 2);
                y1 = Math.max(y1, ly + lh / 2);
            }
            boxes.push({id, x0, x1, y0, y1, ppu});
        }
        return {boxes, behind};
    }

    // Pairwise screen-space overlap score (count + overlap area) among focus-group objects.
    #focusOverlap(posMap, camera, gapPx) {
        const {boxes, behind} = this.#focusScreenBoxes(posMap, camera);
        let count = behind.size;
        let area = behind.size * 1e9;
        const bad = new Set(behind);
        const basePpu = this.plan?.ppu || 1;
        for (let i = 0; i < boxes.length; i++) {
            const a = boxes[i];
            for (let j = i + 1; j < boxes.length; j++) {
                const b = boxes[j];
                const gap = gapPx * Math.min(1, Math.min(a.ppu, b.ppu) / basePpu);
                const ox = Math.min(a.x1, b.x1) - Math.max(a.x0, b.x0) + gap;
                const oy = Math.min(a.y1, b.y1) - Math.max(a.y0, b.y0) + gap;
                if (ox > 0 && oy > 0) {
                    count++;
                    area += ox * oy;
                    bad.add(a.id);
                    bad.add(b.id);
                }
            }
        }
        return {count, area, bad};
    }

    // How much of the group is covered by nearer courses, in "whole courses": a course half hidden
    // counts 0.5. Light brushing between neighbours stays small; real stacking adds up.
    #hiddenAmount(posMap, camera) {
        const {boxes, behind} = this.#focusScreenBoxes(posMap, camera);
        const covered = boxes.map(() => 0);
        for (let i = 0; i < boxes.length; i++) {
            for (let j = i + 1; j < boxes.length; j++) {
                const a = boxes[i];
                const b = boxes[j];
                const ox = Math.min(a.x1, b.x1) - Math.max(a.x0, b.x0);
                const oy = Math.min(a.y1, b.y1) - Math.max(a.y0, b.y0);
                if (ox <= 0 || oy <= 0) continue;
                const k = a.ppu < b.ppu ? i : j; // the farther one is the one being hidden
                const box = boxes[k];
                covered[k] += (ox * oy) / ((box.x1 - box.x0) * (box.y1 - box.y0));
            }
        }
        return covered.reduce((total, c) => total + Math.min(1, c), behind.size);
    }

    // Keep the planeish (x, y) layout and expand side objects in depth along `normal` so all side
    // objects become visible without overlapping from `camera`.
    #buildSpatialTargets(camera) {
        const {origin, right, up, normal} = this.focusFrame;
        const plan = this.plan;
        const byGroup = new Map();
        for (const [node, key] of plan.bandOf) {
            if (!plan.positions.has(node)) continue;
            if (!byGroup.has(key)) byGroup.set(key, []);
            byGroup.get(key).push(node);
        }

        const items = [];
        for (const [key, ids] of byGroup) {
            const sideSign = key[0] === "u" ? -1 : 1;
            const depth = Number(key.slice(1)) || 1;
            ids.sort((a, b) => plan.positions.get(b).y - plan.positions.get(a).y);
            ids.forEach((id, i) => {
                const p = plan.positions.get(id);
                const tier =
                    ids.length === 1
                        ? sideSign * depth
                        : sideSign * (i % 2 === 0 ? 1 : -1) * (0.7 + 0.3 * depth + 0.45 * Math.floor(i / 2));
                const baseZ = tier * FOCUS_EXPAND_STEP;
                items.push({id, x: p.x, y: p.y, baseZ, z: baseZ});
            });
        }

        const posMap = new Map([[this.selected, origin.clone()]]);
        const evalPos = (item, z) =>
            origin
                .clone()
                .addScaledVector(right, item.x)
                .addScaledVector(up, item.y)
                .addScaledVector(normal, z);
        const fillMap = () => {
            for (const item of items) posMap.set(item.id, evalPos(item, item.z));
        };

        let bestZs = items.map((item) => item.baseZ);
        let bestScore = {count: Infinity, area: Infinity};

        for (const scale of [1, 1.25, 1.55, 1.9, 2.35]) {
            for (const item of items) item.z = item.baseZ * scale;
            fillMap();
            let score = this.#focusOverlap(posMap, camera, 4);
            const maxSpan = FOCUS_EXPAND_STEP * 3.2 * scale;
            for (let pass = 0; pass < 3 && score.count > 0; pass++) {
                for (const item of items) {
                    if (!score.bad.has(item.id)) continue;
                    let winnerZ = item.z;
                    let winnerScore = score;
                    for (let step = 0; step <= 24; step++) {
                        const candidateZ = -maxSpan + (2 * maxSpan * step) / 24;
                        posMap.set(item.id, evalPos(item, candidateZ));
                        const trial = this.#focusOverlap(posMap, camera, 4);
                        if (
                            trial.count < winnerScore.count ||
                            (trial.count === winnerScore.count && trial.area < winnerScore.area - 1)
                        ) {
                            winnerZ = candidateZ;
                            winnerScore = trial;
                            if (trial.count === 0) break;
                        }
                    }
                    item.z = winnerZ;
                    posMap.set(item.id, evalPos(item, item.z));
                    score = winnerScore;
                    if (score.count === 0) break;
                }
            }
            if (
                score.count < bestScore.count ||
                (score.count === bestScore.count && score.area < bestScore.area)
            ) {
                bestScore = score;
                bestZs = items.map((item) => item.z);
            }
            if (score.count === 0) break;
        }

        items.forEach((item, i) => {
            item.z = bestZs[i];
        });
        fillMap();

        const targets = new Map();
        for (const [node, group] of this.nodeGroups) {
            targets.set(node, posMap.get(node) ?? group.userData.home);
        }
        return targets;
    }

    // On the first rotation after a selection, look ahead: would the flat group hide courses when
    // seen well from the side, in the direction the user is turning? Spread it once, or never.
    #checkSpatial() {
        if (this.spatialDecided || this.mode !== "3d" || !this.selected) return;
        if (!this.baseTargets || !this.focusFrame || !this.plan?.bandOf.size) return;

        const dir = this.camera.position.clone().sub(this.controls.target).normalize();
        if (dir.angleTo(this.focusNormal) < SPATIAL_MIN_ANGLE) return; // a pan or zoom, not a turn
        this.spatialDecided = true;

        const axis = new THREE.Vector3().crossVectors(this.focusNormal, dir).normalize();
        const probeDir = this.focusNormal.clone().applyAxisAngle(axis, SPATIAL_PROBE_ANGLE);
        // judged from the framing distance, so the answer does not depend on the current zoom
        const {target, distance} = this.focusFrame;
        const probe = this.camera.clone();
        probe.position.copy(target).addScaledVector(probeDir, distance);
        probe.lookAt(target);
        probe.updateMatrixWorld(true);
        if (this.#hiddenAmount(this.baseTargets, probe) < SPATIAL_MIN_HIDDEN) return;

        this.spatial = true;
        this.spatialTargets = this.#buildSpatialTargets(probe);
        this.#startMotion(this.spatialTargets, null);
    }

    #currentView() {
        return {
            target: this.controls.target.clone(),
            position: this.camera.position.clone(),
            zoom: this.camera.zoom,
        };
    }

    #moveCamera(view) {
        this.steering = true;
        this.controls.target.copy(view.target);
        this.camera.position.copy(view.position);
        this.camera.zoom = view.zoom;
        this.camera.updateProjectionMatrix();
        this.controls.update();
        this.steering = false;
        this.#updateZoom();
    }

    // The user took over the camera: let the nodes finish, but stop steering the view.
    #releaseCamera() {
        if (this.motion) this.motion.view = null;
    }

    #startMotion(targets, view) {
        // a relocation replaces the arrival animation, picking up from wherever the shapes are
        this.arrival = null;
        this.reveal = 1;
        const items = [];
        let latest = 0;
        for (const [id, group] of this.nodeGroups) {
            group.userData.tween = null;
            group.userData.pop = 1;
            const to = targets.get(id);
            if (!to || group.position.distanceToSquared(to) < 1) continue;
            const p = this.plan?.positions.get(id);
            const delay = p
                ? Math.min(4, Math.round(Math.abs(p.x) / 600)) * RELOCATE_STAGGER_MS
                : 0;
            items.push({id, group, from: group.position.clone(), to: to.clone(), delay});
            latest = Math.max(latest, delay + RELOCATE_MS);
        }
        this.motion = {
            start: performance.now(),
            duration: Math.max(latest, RELOCATE_MS),
            items,
            from: this.#currentView(),
            view,
        };
        this.#applyFocus(false);
        // after a rebuild, edges must also catch up with shapes that are already where they belong
        this.#refreshEdges(new Set(this.nodeGroups.keys()));
        if (REDUCED_MOTION) this.#stepMotion(Infinity);
        this.#render();
        this.#startLoop();
    }

    #stepMotion(now) {
        const motion = this.motion;
        if (!motion) return false;
        const elapsed = now - motion.start;
        const moved = new Set();
        for (const item of motion.items) {
            const t = clamp((elapsed - item.delay) / RELOCATE_MS, 0, 1);
            item.group.position.lerpVectors(item.from, item.to, easeOutCubic(t));
            moved.add(item.id);
        }
        this.#refreshEdges(moved);
        const done = elapsed >= motion.duration;
        if (motion.view) {
            const t = easeOutCubic(clamp(elapsed / RELOCATE_MS, 0, 1));
            const {from, view} = motion;
            const target = from.target.clone().lerp(view.target, t);
            // turn and dolly around the target, so the camera never cuts through the graph
            const a = from.position.clone().sub(from.target);
            const b = view.position.clone().sub(view.target);
            const lengthA = a.length() || 1;
            const lengthB = b.length() || 1;
            const turn = new THREE.Quaternion().setFromUnitVectors(a.normalize(), b.normalize());
            const offset = a
                .applyQuaternion(new THREE.Quaternion().slerp(turn, t))
                .multiplyScalar(lengthA * (lengthB / lengthA) ** t);
            this.#moveCamera({
                target,
                position: target.clone().add(offset),
                // interpolated geometrically, so zooming feels even
                zoom: from.zoom * (view.zoom / from.zoom) ** t,
            });
        }
        if (done) this.motion = null;
        return !done;
    }

    #paintNode(group) {
        const alpha = group.userData.alpha;
        for (const {mat, base} of group.userData.mats ?? [])
            mat.opacity = base * alpha;
        for (const child of group.children) {
            if (child.isSprite) child.material.opacity = alpha * this.reveal;
        }
    }

    // ---- camera ----------------------------------------------------------------------------------

    #setMode(mode, fit) {
        const previousTarget = this.controls?.target.clone();
        this.controls?.dispose();
        const width = Math.max(this.host.clientWidth, 1);
        const height = Math.max(this.host.clientHeight, 1);
        if (mode === "2d") {
            const viewHeight =
                Math.max(this.bounds2d.maxY - this.bounds2d.minY, 1) * FIT_PADDING;
            this.camera = new THREE.OrthographicCamera(
                -((viewHeight * width) / height) / 2,
                (viewHeight * width) / height / 2,
                viewHeight / 2,
                -viewHeight / 2,
                0.1,
                50000,
            );
        } else {
            this.camera = new THREE.PerspectiveCamera(
                48,
                width / height,
                0.1,
                100000,
            );
        }
        this.controls = new OrbitControls(this.camera, this.renderer.domElement);
        this.controls.enableDamping = false;
        this.controls.screenSpacePanning = true;
        this.controls.minDistance = 80;
        this.controls.maxDistance = 50000;
        if (mode === "2d") {
            this.controls.enableRotate = false;
            this.controls.mouseButtons.LEFT = THREE.MOUSE.PAN;
            this.controls.mouseButtons.RIGHT = THREE.MOUSE.PAN;
        }
        this.controls.addEventListener("start", () => {
            this.orbiting = true;
        });
        this.controls.addEventListener("end", () => {
            this.orbiting = false;
        });
        this.controls.addEventListener("change", () => {
            // our own camera animation also fires "change": only the user's input takes over
            if (this.steering) return;
            if (this.orbiting) {
                this.#releaseCamera();
                this.#checkSpatial();
            }
            this.#updateZoom();
            this.#render();
        });

        if (fit || !previousTarget) this.#fitCamera();
        else {
            this.controls.target.copy(previousTarget);
            this.camera.position.set(
                previousTarget.x,
                previousTarget.y,
                previousTarget.z + 1000,
            );
            this.controls.update();
        }
        this.#updateZoom();
        this.#render();
    }

    // Everything that must be on screen: whole category circles, their titles and any dragged nodes.
    #contentBounds() {
        const b = {
            minX: Infinity,
            minY: Infinity,
            maxX: -Infinity,
            maxY: -Infinity,
        };
        const grow = (x0, y0, x1, y1) => {
            b.minX = Math.min(b.minX, x0);
            b.maxX = Math.max(b.maxX, x1);
            b.minY = Math.min(b.minY, y0);
            b.maxY = Math.max(b.maxY, y1);
        };
        for (const g of this.groupLayout?.values() ?? []) {
            grow(
                g.x - g.radius,
                g.y - g.radius,
                g.x + g.radius,
                g.y + g.radius + TITLE_MARGIN * 0.35,
            );
        }
        for (const [id, node] of this.nodeGroups) {
            const p = this.positions.get(id) ?? node.position;
            grow(
                p.x - NODE_RADIUS * 2,
                p.y - NODE_RADIUS * 2,
                p.x + NODE_RADIUS * 2,
                p.y + NODE_RADIUS * 2,
            );
        }
        return Number.isFinite(b.minX)
            ? b
            : {minX: -1, minY: -1, maxX: 1, maxY: 1};
    }

    #fitCamera() {
        if (!this.controls || !this.camera) return;
        const canvas = this.renderer.domElement;
        const aspect = canvas.clientWidth / Math.max(canvas.clientHeight, 1);

        if (this.mode === "2d") {
            const {minX, maxX, minY, maxY} = this.#contentBounds();
            const center = new THREE.Vector3((minX + maxX) / 2, (minY + maxY) / 2, 0);
            const width = Math.max(maxX - minX, 1);
            const height = Math.max(maxY - minY, 1);
            const ch = Math.max(canvas.clientHeight, 1);
            const cw = Math.max(canvas.clientWidth, 1);
            const needH =
                height / Math.max(0.2, 1 - (FIT_PAD_PX.top + FIT_PAD_PX.bottom) / ch);
            const needW = width / Math.max(0.2, 1 - (2 * FIT_PAD_PX.side) / cw);
            const viewWidth = Math.max(needH * aspect, needW);
            const viewHeight = viewWidth / aspect;
            // content sits between the pixel margins, not in the middle of the canvas
            center.y +=
                ((FIT_PAD_PX.top - FIT_PAD_PX.bottom) / 2) * (viewHeight / ch) * -1;
            this.camera.left = -viewWidth / 2;
            this.camera.right = viewWidth / 2;
            this.camera.top = viewHeight / 2;
            this.camera.bottom = -viewHeight / 2;
            this.camera.zoom = 1;
            this.camera.position.set(center.x, center.y, 10000);
            this.camera.lookAt(center);
            this.camera.updateProjectionMatrix();
            this.fitDistance = 1;
            this.controls.target.copy(center);
        } else {
            // Closest view of the disc outlines from the default angle, centred in the area the
            // on-screen controls leave free.
            const points = this.fitPoints.length ? this.fitPoints : [new THREE.Vector3()];
            const direction = new THREE.Vector3(
                Math.sin(VIEW_AZIMUTH) * Math.cos(VIEW_ELEVATION),
                Math.sin(VIEW_ELEVATION),
                Math.cos(VIEW_AZIMUTH) * Math.cos(VIEW_ELEVATION),
            );
            const right = new THREE.Vector3().crossVectors(Y_AXIS, direction).normalize();
            const up = new THREE.Vector3().crossVectors(direction, right);
            const cw = Math.max(canvas.clientWidth, 1);
            const ch = Math.max(canvas.clientHeight, 1);
            const tanV = Math.tan(THREE.MathUtils.degToRad(this.camera.fov / 2));
            // usable part of the screen, as limits in normalised device coordinates
            const top = Math.max(0.3, 1 - (2 * FIT_PAD_PX.top) / ch);
            const bottom = Math.max(0.3, 1 - (2 * FIT_PAD_PX.bottom) / ch);
            const side = Math.max(0.4, 1 - (2 * FIT_PAD_PX.side) / cw);
            const tanX = tanV * aspect * side;
            const tanUp = tanV * top;
            const tanDown = tanV * bottom;

            const lo = new THREE.Vector3(Infinity, Infinity, Infinity);
            const hi = new THREE.Vector3(-Infinity, -Infinity, -Infinity);
            for (const point of points) {
                lo.min(point);
                hi.max(point);
            }
            const origin = lo.add(hi).multiplyScalar(0.5);
            /** @type {{x: number, y: number, z: number}[]} */
            const local = points.map((point) => {
                const v = point.clone().sub(origin);
                return {x: v.dot(right), y: v.dot(up), z: v.dot(direction)};
            });
            // Each screen edge gives one linear bound per point; opposite edges together fix both the
            // smallest distance and where to aim.
            const reach = (sign, axis, tan) =>
                Math.max(...local.map((p) => sign * (axis === "x" ? p.x : p.y) + p.z * tan));
            const xMax = reach(1, "x", tanX);
            const xMin = reach(-1, "x", tanX);
            const yMax = reach(1, "y", tanUp);
            const yMin = reach(-1, "y", tanDown);
            const distance = Math.max(
                100,
                (xMax + xMin) / (2 * tanX),
                (yMax + yMin) / (tanUp + tanDown),
            );
            // centre what is actually projected: with depth, the middle of the bounds is slightly off
            let left = Math.min(...local.map((p) => p.x));
            let rightmost = Math.max(...local.map((p) => p.x));
            for (let i = 0; i < 30; i++) {
                const mid = (left + rightmost) / 2;
                /** @type {number[]} */
                const screen = local.map((p) => (p.x - mid) / (distance - p.z));
                if (Math.max(...screen) + Math.min(...screen) > 0) left = mid;
                else rightmost = mid;
            }
            const shiftX = (left + rightmost) / 2;
            // aim between the lowest and highest camera height that still shows everything
            const shiftY = (yMax - distance * tanUp + (distance * tanDown - yMin)) / 2;
            const center = origin.addScaledVector(right, shiftX).addScaledVector(up, shiftY);

            this.fitDistance = distance;
            this.camera.position.copy(center).addScaledVector(direction, distance);
            this.camera.lookAt(center);
            this.camera.updateProjectionMatrix();
            this.controls.target.copy(center);
        }
        this.controls.update();
    }

    #resize() {
        if (!this.renderer || !this.camera) return;
        const width = Math.max(this.host.clientWidth, 1);
        const height = Math.max(this.host.clientHeight, 1);
        this.renderer.setSize(width, height);
        if (this.mode === "3d") this.camera.aspect = width / height;
        else {
            const viewHeight = this.camera.top - this.camera.bottom;
            const viewWidth = (viewHeight * width) / height;
            this.camera.left = -viewWidth / 2;
            this.camera.right = viewWidth / 2;
        }
        this.camera.updateProjectionMatrix();
        this.controls?.update();
        if (this.selected) this.#relocate(this.selected, {keep: true});
        this.#render();
    }

    // ---- focus: selection wins, otherwise whatever the pointer rests on ----------------------------

    #setHover(id) {
        if (id === this.hover) return;
        this.hover = id;
        this.renderer.domElement.style.cursor = id ? "pointer" : "";
        this.#applyFocus();
        this.#startLoop();
    }

    #applyFocus(render = true) {
        const focus = this.selected ?? this.hover;
        const related = new Set();
        const predecessorEdges = new Set();
        const successorEdges = new Set();
        if (focus) {
            related.add(focus);
            this.#walk(focus, this.incoming, related, predecessorEdges);
            this.#walk(focus, this.outgoing, related, successorEdges);
        }
        this.related = related;
        const reveal = this.reveal;

        // Inside a focus group, clicking or hovering another course narrows focus to that course's
        // own chain (kept within the group); everything else in the group dims, while the outer
        // selected course stays lit.
        let inner = null;
        const innerPred = new Set();
        const innerSucc = new Set();
        const innerTarget =
            this.selected &&
            this.innerSelected &&
            this.innerSelected !== this.selected &&
            related.has(this.innerSelected)
                ? this.innerSelected
                : this.selected &&
                !this.innerSelected &&
                this.hover &&
                this.hover !== this.selected &&
                related.has(this.hover)
                    ? this.hover
                    : null;
        if (innerTarget) {
            inner = new Set([innerTarget]);
            this.#walk(innerTarget, this.incoming, inner, innerPred);
            this.#walk(innerTarget, this.outgoing, inner, innerSucc);
            for (const id of [...inner]) if (!related.has(id)) inner.delete(id);
        }

        for (const [id, group] of this.nodeGroups) {
            group.userData.alphaTarget = !focus
                ? 1
                : !related.has(id)
                    ? this.selected
                        ? NODE_FADED
                        : 0.16
                    : inner && !inner.has(id) && id !== this.selected
                        ? INNER_FADED
                        : 1;
            if (REDUCED_MOTION) group.userData.alpha = group.userData.alphaTarget;
            this.#paintNode(group);
            group.userData.focusTarget =
                id === this.selected
                    ? 1.18
                    : id === this.innerSelected
                        ? 1.14
                        : id === this.hover
                            ? 1.12
                            : 1;
        }

        const lit = [];
        for (const edge of this.edgeObjects) {
            const key = `${edge.source}\0${edge.target}`;
            const inGroupEdge =
                this.selected && related.has(edge.source) && related.has(edge.target);
            const isOuterLit = predecessorEdges.has(key) || successorEdges.has(key);
            const isInnerLit =
                !!inner &&
                inGroupEdge &&
                (innerPred.has(key) || innerSucc.has(key));
            if (!focus) {
                edge.lineMaterial.color.set(edge.color);
                edge.arrowMaterial.color.set(edge.color);
                edge.line.material.opacity = edge.opacity * reveal;
                edge.arrow.material.opacity = edge.arrowOpacity * reveal;
            } else if (isOuterLit || isInnerLit) {
                const up = inner ? innerPred.has(key) : predecessorEdges.has(key);
                const color = up ? palette().status.critical : palette().groups[0];
                edge.lineMaterial.color.set(color);
                edge.arrowMaterial.color.set(color);
                const on = !inner || isInnerLit;
                edge.line.material.opacity = edge.arrow.material.opacity =
                    (on ? 1 : INNER_EDGE_FADED) * reveal;
                if (on) lit.push(edge);
            } else {
                edge.line.material.opacity = edge.arrow.material.opacity = this.selected
                    ? 0
                    : EDGE_DIM * reveal;
            }
        }
        this.#syncParticles(lit);
        if (render) this.#render();
        this.#startLoop();
    }

    // Little packets travel along the highlighted prerequisite chain, in the direction of dependency.
    #syncParticles(lit) {
        for (const particle of this.particles) this.scene.remove(particle.mesh);
        this.particles = [];
        if (REDUCED_MOTION || !lit.length) return;
        const per = lit.length > 60 ? 1 : 2;
        lit.forEach((edge, i) => {
            for (let k = 0; k < per; k++) {
                const mesh = new THREE.Mesh(
                    this.particleGeometry,
                    this.particleMaterial,
                );
                mesh.renderOrder = 4;
                this.scene.add(mesh);
                this.particles.push({
                    mesh,
                    edge,
                    phase: (k / per + (i % 7) * 0.13) % 1,
                });
            }
        });
    }

    #walk(id, adjacency, related, edgeSet) {
        const seen = new Set([id]);
        const queue = [id];
        for (let i = 0; i < queue.length; i++) {
            for (const next of adjacency.get(queue[i]) ?? []) {
                edgeSet.add(
                    adjacency === this.incoming
                        ? `${next}\0${queue[i]}`
                        : `${queue[i]}\0${next}`,
                );
                if (seen.has(next)) continue;
                seen.add(next);
                related.add(next);
                queue.push(next);
            }
        }
    }

    // ---- pointer ---------------------------------------------------------------------------------

    #pointerDown(event) {
        if (event.button !== 0) return;
        const id = this.#pickNode(event);
        if (id) {
            this.controls.enabled = false;
            this.drag = {
                id,
                x: event.clientX,
                y: event.clientY,
                moved: false,
                plane: null,
            };
            this.renderer.domElement.setPointerCapture(event.pointerId);
        } else {
            this.drag = {
                id: null,
                x: event.clientX,
                y: event.clientY,
                moved: false,
                plane: null,
            };
        }
    }

    #pointerMove(event) {
        // panning or rotating with another button: no hover flicker or picking cost
        if (!this.drag && event.buttons) return;
        if (this.drag && !this.drag.id) {
            this.drag.moved ||=
                Math.hypot(event.clientX - this.drag.x, event.clientY - this.drag.y) >
                4;
            return;
        }
        if (this.drag?.id) {
            const dx = event.clientX - this.drag.x;
            const dy = event.clientY - this.drag.y;
            if (!this.drag.moved && Math.hypot(dx, dy) > 4) {
                this.drag.moved = true;
                const node = this.nodeGroups.get(this.drag.id);
                // take this course over wherever it is right now; everything else keeps moving
                if (this.motion) {
                    this.motion.view = null;
                    this.motion.items = this.motion.items.filter((item) => item.id !== this.drag.id);
                }
                const normal = this.camera.getWorldDirection(new THREE.Vector3());
                this.drag.plane = new THREE.Plane().setFromNormalAndCoplanarPoint(
                    normal,
                    node.position,
                );
            }
            if (this.drag.moved) this.#dragNode(event);
            return;
        }

        const id = this.#pickNode(event);
        const course = id ? this.courseById.get(id) : null;
        this.renderer.domElement.title = course
            ? `${course.display_id || course.id} — ${course.name} | ${course.credits} TC | ${course.term ? `Term ${course.term}` : statusOf(course)}`
            : "";
        this.#setHover(id);
    }

    #pointerUp() {
        if (!this.drag) return;
        const {id, moved} = this.drag;
        this.#endDrag();
        if (id && moved) this.#render();
        else if (id) this.onSelect(id);
        else if (!moved) this.onClear();
    }

    #endDrag() {
        if (this.controls) this.controls.enabled = true;
        this.drag = null;
    }

    /** @param {PointerEvent} event */
    #pointerPoint(event) {
        const rect = this.renderer.domElement.getBoundingClientRect();
        return new THREE.Vector2(
            ((event.clientX - rect.left) / rect.width) * 2 - 1,
            -((event.clientY - rect.top) / rect.height) * 2 + 1,
        );
    }

    #dragNode(event) {
        const point = this.#pointerPoint(event);
        const raycaster = new THREE.Raycaster(new THREE.Vector3(), new THREE.Vector3(0, 0, -1));
        raycaster.setFromCamera(point, this.camera);
        const world = raycaster.ray.intersectPlane(
            this.drag.plane,
            new THREE.Vector3(),
        );
        if (!world) return;

        const node = this.nodeGroups.get(this.drag.id);
        node.userData.tween = null;
        node.position.copy(world);
        // a drag inside the focus group is temporary; otherwise it moves the course for good
        if (!this.selected) {
            node.userData.home.copy(world);
            this.positions.set(this.drag.id, {x: world.x, y: world.y});
        }
        this.#refreshEdges(new Set([this.drag.id]));
        this.#render();
    }

    #pickNode(event) {
        const point = this.#pointerPoint(event);
        const raycaster = new THREE.Raycaster(new THREE.Vector3(), new THREE.Vector3(0, 0, -1));
        raycaster.setFromCamera(point, this.camera);
        // while a course is selected the faded ones behind it are not clickable
        const meshes = this.selected
            ? this.nodeMeshes.filter((m) => this.related.has(m.userData.courseId))
            : this.nodeMeshes;
        const hit = raycaster.intersectObjects(meshes, false)[0];
        return hit?.object.userData.courseId ?? null;
    }

    #updateZoom() {
        const zoom =
            this.mode === "2d"
                ? Math.round(this.camera.zoom * 100)
                : Math.round(
                    (this.fitDistance /
                        this.camera.position.distanceTo(this.controls.target)) *
                    100,
                );
        this.host.dataset.zoom = String(zoom);
        this.host.dispatchEvent(new CustomEvent("graphzoom", {detail: {zoom}}));
    }

    // ---- labels ----------------------------------------------------------------------------------

    // Pixels per world unit at a world point (orthographic: constant; perspective: depends on depth).
    #ppuAt(point, canvasHeight) {
        if (this.mode === "2d")
            return (
                (canvasHeight / (this.camera.top - this.camera.bottom)) *
                this.camera.zoom
            );
        const depth = -point.clone().applyMatrix4(this.camera.matrixWorldInverse).z;
        return depth > 1
            ? canvasHeight /
            (2 * depth * Math.tan(THREE.MathUtils.degToRad(this.camera.fov / 2)))
            : 0;
    }

    // Category titles always show. Course labels keep a readable on-screen size (enlarged when zoomed
    // out, but never wider than a few cells), and where they would still collide with another label, a
    // title or another course's shape, the more important one wins: related to the focused course, pinned,
    // critical, scheduled, passed, then the rest. Hidden labels return as you zoom in.
    #updateLabels() {
        if (!this.camera || !this.controls || !this.labels.length) return;
        this.camera.updateMatrixWorld();
        const canvas = this.renderer.domElement;
        const width = Math.max(canvas.clientWidth, 1);
        const height = Math.max(canvas.clientHeight, 1);
        const point = new THREE.Vector3();
        const placed = [];
        const screenRect = (world, ppu, w, h, owner) => {
            point.copy(world).project(this.camera);
            const cx = (point.x * 0.5 + 0.5) * width;
            const cy = (-point.y * 0.5 + 0.5) * height;
            return {
                x0: cx - (w * ppu) / 2,
                x1: cx + (w * ppu) / 2,
                y0: cy - (h * ppu) / 2,
                y1: cy + (h * ppu) / 2,
                owner,
            };
        };
        const hits = (r, owner) =>
            placed.some(
                (o) =>
                    o.owner !== owner &&
                    r.x0 < o.x1 + 3 &&
                    r.x1 > o.x0 - 3 &&
                    r.y0 < o.y1 + 3 &&
                    r.y1 > o.y0 - 3,
            );

        for (const label of this.labels) {
            if (label.kind !== "group") continue;
            const ppu = this.#ppuAt(label.anchor, height);
            const s =
                ppu > 0
                    ? clamp(label.target / (label.h * ppu), 0.6, Math.max(0.6, label.cap))
                    : 1;
            label.sprite.scale.set(label.w * s, label.h * s, 1);
            label.sprite.position.copy(label.anchor);
            label.sprite.visible = ppu > 0 && !this.selected;
            if (label.sprite.visible)
                placed.push(
                    screenRect(label.anchor, ppu, label.w * s, label.h * s, null),
                );
        }
        // shapes are obstacles for minor labels only: the plan's own courses (scheduled, passed, critical,
        // pinned, related to the focus) are allowed to sit over a neighbouring shape rather than disappear
        const shapeRects = [];
        for (const [id, group] of this.nodeGroups) {
            if (this.selected && !this.related.has(id)) continue;
            const ppu = this.#ppuAt(group.position, height);
            if (ppu > 0)
                shapeRects.push(
                    screenRect(
                        group.position,
                        ppu,
                        NODE_RADIUS * 2.3,
                        NODE_RADIUS * 2.3,
                        id,
                    ),
                );
        }

        const candidates = [];
        for (const label of this.labels) {
            if (label.kind !== "name") continue;
            const group = this.nodeGroups.get(label.courseId);
            if (!group) {
                label.sprite.visible = false;
                continue;
            }
            const ppu = this.#ppuAt(group.position, height);
            // in the focus group the layout has already reserved room for labels of this size
            const inFocus = !!this.selected && this.related.has(label.courseId);
            if (this.selected && !inFocus) {
                label.sprite.visible = false;
                continue;
            }
            const cap = inFocus
                ? (this.plan?.labelScale ?? 1)
                : Math.min(NAME_MAX_BOOST, (LABEL_CELL_FACTOR * 310) / label.w);
            const s =
                ppu > 0
                    ? clamp(
                        (inFocus ? FOCUS.targetTextPx : NAME_TARGET_PX) / (NAME_FONT * ppu),
                        1,
                        Math.max(1, cap),
                    )
                    : 1;
            const w = label.w * s;
            const h = label.h * s;
            label.sprite.scale.set(w, h, 1);
            label.sprite.position.set(0, -(label.drop + 8 + h / 2), 0);
            const readable = ppu > 0 && NAME_FONT * ppu * s >= NAME_MIN_PX;
            let rank = label.rank;
            if (this.related.size && this.related.has(label.courseId)) rank += 100;
            if (label.courseId === this.hover || label.courseId === this.selected)
                rank += 100;
            const world = group.position.clone();
            world.y += label.sprite.position.y * group.scale.y;
            if (inFocus) {
                label.sprite.visible = ppu > 0; // every pre/post course keeps its label
                continue;
            }
            candidates.push({label, ppu, w, h, rank, world, readable});
        }
        candidates.sort((a, b) => b.rank - a.rank);
        for (const c of candidates) {
            if (!c.readable) {
                c.label.sprite.visible = false;
                continue;
            }
            const rect = screenRect(c.world, c.ppu, c.w, c.h, c.label.courseId);
            const onScreen =
                rect.x1 > 0 && rect.x0 < width && rect.y1 > 0 && rect.y0 < height;
            const minor = c.rank < 30;
            const blockedByShape =
                minor &&
                shapeRects.some(
                    (o) =>
                        o.owner !== c.label.courseId &&
                        rect.x0 < o.x1 &&
                        rect.x1 > o.x0 &&
                        rect.y0 < o.y1 &&
                        rect.y1 > o.y0,
                );
            if (!onScreen || blockedByShape || hits(rect, c.label.courseId)) {
                c.label.sprite.visible = false;
                continue;
            }
            c.label.sprite.visible = true;
            placed.push(rect);
        }
    }

    #render() {
        if (!this.renderer || !this.camera) return;
        this.#updateLabels();
        this.renderer.render(this.scene, this.camera);
    }
}
