import * as THREE from "../../vendor/three/three.module.js";
import { OrbitControls } from "../../vendor/three/OrbitControls.js";
import { GRAPH, REDUCED_MOTION } from "../config.js";
import { groupOf, shortName, statusOf } from "../model.js";
import { palette } from "../theme.js";
import { layoutCategories, prerequisiteDepths } from "./layout.js";

// ---- projector-scale tuning ------------------------------------------------------------------
const NODE_RADIUS = 80;        // base size of every course shape (originally 48)
const LAYOUT_SCALE = 1.35;     // spreads the 2D layout so the bigger shapes do not collide
// Course labels are wrapped text blocks (code + name), sized in world units like the old Cytoscape
// labels. Zoomed out they are enlarged toward NAME_TARGET_PX; overlapping ones are culled by priority
// instead of being squeezed into unreadable slivers.
const NAME_FONT = 38;          // world units
const NAME_WRAP = 340;         // widest line, world units
const NAME_LINES = 3;          // longer names end in an ellipsis
const NAME_TARGET_PX = 22;     // preferred on-screen text height when zoomed out
const NAME_MAX_BOOST = 2.6;    // never enlarge a label more than this
const NAME_MIN_PX = 9;         // below this a label is hidden instead of drawn as mush
const GROUP_LABEL_PX = 64;     // target on-screen height of a category title plate
const TITLE_MARGIN = 190;      // room above a category circle for its title
const TEXT_SCALE = 3;          // title canvases are drawn at 3x for sharp text on large screens
const NAME_TEXT_SCALE = 2;     // name blocks (there are many: keep texture memory sane)
const EDGE_RADIUS = 5.5;       // prerequisite line thickness
const EDGE_GAP = NODE_RADIUS * 1.32;
const FIT_PADDING = 1.03;
const SPREAD_3D = 1.45;        // pushes the category clusters apart in 3D
const DEPTH_STEP_3D = 300;     // prerequisite levels sit this far apart on the depth axis
const VIEW_AZIMUTH = 0.5;      // default 3D viewing angle, so depth is visible straight away
const VIEW_ELEVATION = 0.32;
const clamp = (value, min, max) => Math.min(max, Math.max(min, value));

// Bauhaus vocabulary: triangle = critical path, sphere/circle = scheduled, square = everything else.
// Distance from the shape's centre to its flat edge, in node radii (used to size outlines and labels).
const INRADIUS = { circle: 1, square: 0.875, triangle: 0.625 };
const RING_INK = 0.17;         // ink outline thickness, in node radii
const RING_PIN_BLUE = 0.34;    // pinned: blue ring ends here ...
const RING_PIN_INK = 0.46;     // ... and a second ink ring closes it

function themeVars() {
  const root = getComputedStyle(document.documentElement);
  const read = (name, fallback) => root.getPropertyValue(name).trim() || fallback;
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
function makeLabel(text, {
  color, background, border, font, round,
  width = 300, height = 80, weight = 800, plain = false, strike = false,
}) {
  const canvas = document.createElement("canvas");
  canvas.width = width * TEXT_SCALE;
  canvas.height = height * TEXT_SCALE;
  const context = canvas.getContext("2d");
  context.scale(TEXT_SCALE, TEXT_SCALE);
  if (!plain) {
    const inset = 3;
    context.beginPath();
    if (round && context.roundRect) context.roundRect(inset, inset, width - 2 * inset, height - 2 * inset, height * 0.28);
    else context.rect(inset, inset, width - 2 * inset, height - 2 * inset);
    context.fillStyle = background;
    context.fill();
    context.strokeStyle = border;
    context.lineWidth = 5;
    context.stroke();
  }
  context.fillStyle = color;
  context.font = `${weight} ${Math.round(height * (plain ? 0.62 : 0.58))}px ${font}`;
  context.textAlign = "center";
  context.textBaseline = "middle";
  const maxWidth = width - (plain ? 6 : 24);
  context.fillText(String(text), width / 2, height / 2 + 2, maxWidth);
  if (strike) {
    const textWidth = Math.min(context.measureText(String(text)).width, maxWidth);
    context.fillRect(width / 2 - textWidth / 2, height / 2 - 2, textWidth, 6);
  }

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
    else { lines.push(line); line = word; }
  }
  if (line) lines.push(line);
  if (lines.length <= maxLines) return lines;
  const kept = lines.slice(0, maxLines);
  let last = kept[maxLines - 1];
  while (last.length > 1 && context.measureText(`${last}…`).width > maxWidth) last = last.slice(0, -1);
  kept[maxLines - 1] = `${last.trimEnd()}…`;
  return kept;
}

// Course code on the first line, the name wrapped underneath, on a translucent paper backing.
function makeNameBlock(code, name, { color, font, strike }) {
  const F = NAME_FONT;
  const pad = 9;
  const lineHeight = F * 1.16;
  const probe = document.createElement("canvas").getContext("2d");
  probe.font = `700 ${F}px ${font}`;
  const lines = wrapLines(probe, name, NAME_WRAP, NAME_LINES);
  const widest = Math.max(0, ...lines.map((line) => probe.measureText(line).width));
  probe.font = `800 ${F * 0.92}px ${font}`;
  const codeWidth = probe.measureText(code).width;
  const w = Math.ceil(Math.min(NAME_WRAP, Math.max(widest, codeWidth)) + pad * 2);
  const h = Math.ceil(lineHeight * (lines.length + 1) + pad * 2);

  const canvas = document.createElement("canvas");
  canvas.width = w * NAME_TEXT_SCALE;
  canvas.height = h * NAME_TEXT_SCALE;
  const context = canvas.getContext("2d");
  context.scale(NAME_TEXT_SCALE, NAME_TEXT_SCALE);
  context.fillStyle = "rgba(255, 255, 255, 0.9)";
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
  return { texture, w, h };
}

function measureText(text, font, size, weight = 800) {
  const context = document.createElement("canvas").getContext("2d");
  context.font = `${weight} ${size}px ${font}`;
  return context.measureText(text).width;
}

export class ThreeGraphRenderer {
  constructor(host, data, groups, { mode = "2d", getPrefs, onSelect, onClear }) {
    this.host = host;
    this.groups = groups;
    this.mode = mode;
    this.getPrefs = getPrefs;
    this.onSelect = onSelect;
    this.onClear = onClear;
    this.renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    this.renderer.setSize(host.clientWidth, host.clientHeight);
    this.renderer.outputColorSpace = THREE.SRGBColorSpace;
    this.renderer.domElement.setAttribute("aria-label", "Interactive course prerequisite graph");
    this.host.replaceChildren(this.renderer.domElement);

    this.scene = new THREE.Scene();
    this.camera = null;
    this.controls = null;
    this.nodeGroups = new Map();
    this.nodeMeshes = [];
    this.edgeObjects = [];
    this.incoming = new Map();
    this.outgoing = new Map();
    this.courseById = new Map();
    this.resources = new Set();
    this.labels = [];
    this.spheres = [];
    this.destroyed = false;
    this.selected = null;
    this.drag = null;
    this.fitDistance = 1;
    this.resizeObserver = new ResizeObserver(() => this.#resize());
    this.resizeObserver.observe(host);

    this.renderer.domElement.addEventListener("pointerdown", (event) => this.#pointerDown(event));
    this.renderer.domElement.addEventListener("pointermove", (event) => this.#pointerMove(event));
    this.renderer.domElement.addEventListener("pointerup", (event) => this.#pointerUp(event));
    this.renderer.domElement.addEventListener("pointercancel", () => this.#endDrag());

    this.update(data, { fit: true });
    // the theme font may arrive after the first build: redraw the label plates once it has
    document.fonts?.ready.then(() => {
      if (!this.destroyed && this.data) this.update(this.data);
    });
  }

  destroy() {
    this.destroyed = true;
    this.resizeObserver.disconnect();
    this.#cancelFocus();
    this.controls?.dispose();
    this.renderer.dispose();
    this.#clearGraph();
    this.renderer.domElement.remove();
    this.nodeGroups.clear();
    this.nodeMeshes = [];
    this.edgeObjects = [];
  }

  update(data, { fit = false } = {}) {
    const prefs = this.getPrefs();
    // every course is kept, including the unavailable ones: they are drawn as grey squares
    this.data = {
      ...data,
      courses: data.courses.map((course) => ({
        ...course,
        status: statusOf(course),
        pinned: course.id in prefs.pins,
        excluded: prefs.excludes.has(course.id),
      })),
    };
    this.courseById = new Map(this.data.courses.map((course) => [course.id, course]));
    this.selected = this.courseById.has(this.selected) ? this.selected : null;
    this.#buildGraph(this.data);
    if (!this.camera || fit) this.#setMode(this.mode, true);
    else {
      this.#applyFocus();
      this.#render();
    }
  }

  setMode(mode) {
    if (mode !== "2d" && mode !== "3d") return;
    if (this.mode === mode && this.camera) return;
    this.mode = mode;
    this.#buildGraph(this.data);
    this.#setMode(mode, true);
  }

  getCourse(id) {
    return this.courseById.get(id) ?? null;
  }

  select(id) {
    if (!this.courseById.has(id)) return;
    this.selected = id;
    this.#applyFocus();
    this.focusOn(id);
  }

  clearSelection() {
    this.selected = null;
    this.#applyFocus();
  }

  focusOn(id) {
    const node = this.nodeGroups.get(id);
    if (!node || !this.controls) return;
    this.#cancelFocus();
    const targetFrom = this.controls.target.clone();
    const targetTo = node.position.clone();
    const offset = this.camera.position.clone().sub(targetFrom);
    if (this.mode === "2d") {
      this.camera.zoom = Math.max(this.camera.zoom, GRAPH.focusMinZoom);
      this.camera.updateProjectionMatrix();
    } else {
      const currentDistance = offset.length();
      const nextDistance = Math.min(currentDistance, this.fitDistance * 0.55);
      offset.setLength(Math.max(nextDistance, 100));
    }

    if (REDUCED_MOTION) {
      this.controls.target.copy(targetTo);
      this.camera.position.copy(targetTo).add(offset);
      this.controls.update();
      return;
    }

    const cameraFrom = this.camera.position.clone();
    const start = performance.now();
    const animate = (now) => {
      const progress = clamp((now - start) / GRAPH.glideMs, 0, 1);
      const eased = 1 - (1 - progress) ** 3;
      this.controls.target.lerpVectors(targetFrom, targetTo, eased);
      this.camera.position.lerpVectors(cameraFrom, targetTo.clone().add(offset), eased);
      this.controls.update();
      this.#updateZoom();
      this.#render();
      if (progress < 1) this.focusFrame = requestAnimationFrame(animate);
      else this.focusFrame = 0;
    };
    this.focusFrame = requestAnimationFrame(animate);
  }

  fit() {
    this.#cancelFocus();
    this.#fitCamera();
    this.controls?.update();
    this.#updateZoom();
    this.#render();
  }

  zoomBy(factor) {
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

  panByPixels(dx, dy) {
    if (!this.controls || !this.camera) return;
    const canvas = this.renderer.domElement;
    const scale = this.mode === "2d"
      ? 1 / (this.camera.zoom || 1)
      : (this.camera.position.distanceTo(this.controls.target) * 2 * Math.tan(THREE.MathUtils.degToRad(this.camera.fov / 2))) / canvas.clientHeight;
    const right = new THREE.Vector3().setFromMatrixColumn(this.camera.matrix, 0);
    const up = new THREE.Vector3().setFromMatrixColumn(this.camera.matrix, 1);
    const delta = right.multiplyScalar(-dx * scale).add(up.multiplyScalar(dy * scale));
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
    this.nodeGroups.clear();
    this.nodeMeshes = [];
    this.edgeObjects = [];
  }

  #buildGraph(data) {
    this.#clearGraph();
    const { positions, groups, bounds } = layoutCategories(data.courses, data.edges, this.groups.ids);
    for (const p of positions.values()) {
      p.x *= LAYOUT_SCALE;
      p.y *= LAYOUT_SCALE;
    }
    for (const g of groups.values()) {
      g.x *= LAYOUT_SCALE;
      g.y *= LAYOUT_SCALE;
      g.radius *= LAYOUT_SCALE;
    }
    for (const key of ["minX", "maxX", "minY", "maxY"]) bounds[key] *= LAYOUT_SCALE;
    this.#repack(data.courses, positions, groups, bounds);

    const depths = prerequisiteDepths(data.courses, data.edges);
    const depthValues = [...depths.values()];
    const centerDepth = depthValues.length ? (Math.min(...depthValues) + Math.max(...depthValues)) / 2 : 0;
    const zMap = new Map();
    if (this.mode === "3d") this.#layout3d(data, groups, positions, depths, centerDepth, zMap);
    const zOf = (id) => this.mode === "3d" ? (zMap.get(id) ?? 0) : 0;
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
    this.#buildGroups(groups, zOf);
    this.#buildEdges(data.edges, zOf);
    this.#buildNodes(data.courses, zOf);
    this.#applyFocus();
  }

  // Re-pack the category discs into rows that match the viewport's aspect ratio (largest first),
  // so the graph fills a widescreen / projector instead of a tall narrow column.
  #repack(courses, positions, groups, bounds) {
    const blocks = [...groups]
      .map(([id, g]) => ({ g, members: courses.filter((course) => groupOf(course) === id) }))
      .sort((a, b) => b.g.radius - a.g.radius);
    if (!blocks.length) return;
    const gap = NODE_RADIUS * 1.6;
    const aspect = Math.max(0.8, (this.host.clientWidth || 16) / (this.host.clientHeight || 9));
    const area = blocks.reduce((t, b) => t + (2 * b.g.radius + gap) * (2 * b.g.radius + TITLE_MARGIN + gap), 0);
    const rowWidth = Math.max(2 * blocks[0].g.radius, Math.sqrt(area * aspect));
    let x = 0;
    let y = 0;
    let rowHeight = 0;
    const box = { minX: Infinity, minY: Infinity, maxX: -Infinity, maxY: -Infinity };
    for (const { g, members } of blocks) {
      const width = 2 * g.radius;
      const height = width + TITLE_MARGIN;
      if (x > 0 && x + width > rowWidth) { x = 0; y += rowHeight + gap; rowHeight = 0; }
      const nx = x + g.radius;
      const ny = -(y + TITLE_MARGIN + g.radius);
      const dx = nx - g.x;
      const dy = ny - g.y;
      g.x = nx;
      g.y = ny;
      for (const course of members) {
        const p = positions.get(course.id);
        if (p) { p.x += dx; p.y += dy; }
      }
      box.minX = Math.min(box.minX, nx - g.radius); box.maxX = Math.max(box.maxX, nx + g.radius);
      box.minY = Math.min(box.minY, ny - g.radius); box.maxY = Math.max(box.maxY, ny + g.radius);
      x += width + gap;
      rowHeight = Math.max(rowHeight, height);
    }
    Object.assign(bounds, box);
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
    const prism = new THREE.ExtrudeGeometry(triangle, { depth, bevelEnabled: false });
    prism.translate(0, 0, -depth / 2);

    this.shapeGeometry = {
      circle: this.#track(new THREE.SphereGeometry(R, 36, 24)),
      square: this.#track(new THREE.BoxGeometry(R * 1.75, R * 1.75, depth)),
      triangle: this.#track(prism),
    };
    this.shapeEdges = {
      square: this.#track(new THREE.EdgesGeometry(this.shapeGeometry.square)),
      triangle: this.#track(new THREE.EdgesGeometry(this.shapeGeometry.triangle)),
    };
  }

  // 3D: spread the clusters apart, stagger them in depth, and lift each course onto a spherical
  // shell (alternating front / back) so a category fills a ball instead of lying flat.
  #layout3d(data, groups, positions, depths, centerDepth, zMap) {
    const centers = [...groups.values()];
    if (!centers.length) return;
    const cx = centers.reduce((sum, g) => sum + g.x, 0) / centers.length;
    const cy = centers.reduce((sum, g) => sum + g.y, 0) / centers.length;
    const moved = new Map();
    let gi = 0;
    for (const [id, g] of groups) {
      const dx = (g.x - cx) * (SPREAD_3D - 1);
      const dy = (g.y - cy) * (SPREAD_3D - 1);
      g.x += dx;
      g.y += dy;
      g.z = ((gi++ % 3) - 1) * g.radius * 0.9;
      moved.set(id, { dx, dy });
    }
    const count = new Map();
    for (const course of data.courses) {
      const gid = groupOf(course);
      const g = groups.get(gid);
      const p = positions.get(course.id);
      if (!g || !p) continue;
      const { dx, dy } = moved.get(gid);
      p.x += dx;
      p.y += dy;
      const lx = p.x - g.x;
      const ly = p.y - g.y;
      const R = g.radius * 0.9;
      const shell = Math.sqrt(Math.max(0, R * R - lx * lx - ly * ly));
      const k = count.get(gid) ?? 0;
      count.set(gid, k + 1);
      zMap.set(course.id, g.z + (depths.get(course.id) - centerDepth) * DEPTH_STEP_3D + (k % 2 ? 1 : -1) * shell * 0.85);
    }
  }

  #buildGroups(groups, zOf) {
    const colors = palette().groups;
    const theme = themeVars();
    for (const [groupId, group] of groups) {
      const memberIds = [...this.courseById.values()]
        .filter((course) => groupOf(course) === groupId)
        .map((course) => course.id);
      const zValues = memberIds.map(zOf);
      const centerZ = zValues.length ? zValues.reduce((sum, z) => sum + z, 0) / zValues.length : 0;
      const color = colors[this.groups.ids.indexOf(groupId) % colors.length];
      const is3d = this.mode === "3d";
      const sphereRadius = is3d
        ? Math.max(group.radius * 0.5, ...memberIds.map((id) => {
          const n = this.positions.get(id);
          return n ? Math.hypot(n.x - group.x, n.y - group.y, zOf(id) - centerZ) : 0;
        })) + NODE_RADIUS * 1.8
        : group.radius;
      if (is3d) this.spheres.push({ x: group.x, y: group.y, z: centerZ, r: sphereRadius });
      const geometry = this.#track(
        is3d ? new THREE.SphereGeometry(sphereRadius, 36, 24) : new THREE.CircleGeometry(group.radius, 64),
      );
      const material = this.#track(new THREE.MeshBasicMaterial({
        color,
        transparent: true,
        opacity: is3d ? 0.1 : 0.12,
        wireframe: is3d,
        side: THREE.DoubleSide,
        depthWrite: false,
      }));
      const mesh = new THREE.Mesh(geometry, material);
      mesh.renderOrder = -2;
      mesh.position.set(group.x, group.y, centerZ - (is3d ? 0 : 2));
      this.scene.add(mesh);

      if (!is3d) {
        // a solid coloured rim makes each category read as one Bauhaus disc
        const rim = new THREE.Mesh(
          this.#track(new THREE.RingGeometry(group.radius - 14, group.radius, 96)),
          this.#track(new THREE.MeshBasicMaterial({ color, transparent: true, depthWrite: false })),
        );
        rim.renderOrder = -1;
        rim.position.set(group.x, group.y, -1);
        this.scene.add(rim);
      }

      // category title: an ink plate sized to its text, sitting on the top edge of the disc / sphere
      const title = groupTitle(this.groups, groupId).replace(/_/g, " ").toUpperCase();
      const titleWidth = Math.ceil(Math.min(1500, Math.max(260, measureText(title, theme.font, 54) + 80)));
      const sprite = this.#makeSprite(title, {
        color: theme.paper, background: theme.ink, border: theme.ink, font: theme.font, round: theme.round,
        width: titleWidth, height: 90, weight: 800,
      });
      sprite.renderOrder = 6;
      this.scene.add(sprite);
      this.labels.push({
        sprite, kind: "group", w: titleWidth / 2, h: 45, target: GROUP_LABEL_PX,
        cap: (group.radius * 2) / (titleWidth / 2),
        anchor: new THREE.Vector3(group.x, group.y + (is3d ? sphereRadius : group.radius), centerZ),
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
      const opacity = touchesUnavailable ? 0.8 : 0.45;
      const arrowOpacity = touchesUnavailable ? 0.95 : 0.6;

      const startPoint = new THREE.Vector3(start.x, start.y, zOf(edge.source));
      const endPoint = new THREE.Vector3(end.x, end.y, zOf(edge.target));
      const direction = endPoint.clone().sub(startPoint);
      if (direction.lengthSq() < 1) direction.set(1, 0, 0);
      direction.normalize();
      const from = startPoint.clone().addScaledVector(direction, EDGE_GAP);
      const to = endPoint.clone().addScaledVector(direction, -EDGE_GAP);
      const offset = ((index % 5) - 2) * 24;
      const control = from.clone().add(to).multiplyScalar(0.5);
      const xy = new THREE.Vector2(to.x - from.x, to.y - from.y);
      if (xy.lengthSq() > 0) {
        xy.normalize();
        control.x -= xy.y * offset;
        control.y += xy.x * offset;
      }
      const curve = new THREE.QuadraticBezierCurve3(from, control, to);
      const geometry = this.#track(new THREE.TubeGeometry(curve, 16, EDGE_RADIUS, 6, false));
      const material = this.#track(new THREE.MeshBasicMaterial({
        color, transparent: true, opacity, depthWrite: false,
      }));
      const line = new THREE.Mesh(geometry, material);
      const arrow = new THREE.Mesh(
        this.arrowGeometry,
        this.#track(new THREE.MeshBasicMaterial({
          color, transparent: true, opacity: arrowOpacity, depthWrite: false,
        })),
      );
      const tangent = curve.getTangentAt(0.97).normalize();
      arrow.position.copy(curve.getPointAt(0.97));
      arrow.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), tangent);
      this.scene.add(line, arrow);
      this.edgeObjects.push({
        source: edge.source,
        target: edge.target,
        line,
        arrow,
        color,
        opacity,
        arrowOpacity,
      });
    }
  }

  // Triangle = critical path, sphere = scheduled, square = the rest. Unavailable courses stay
  // visible as solid grey squares.
  #shapeKind(course, status) {
    if (status === "unavailable") return "square";
    if (course.critical && status !== "passed") return "triangle";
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
      const lightFill = status === "unselected" || (kind === "circle" && status === "scheduled");
      const outline = course.excluded ? statusColors.critical : unavailable ? statusColors.unavailable : theme.ink;
      const textColor = lightFill ? theme.ink : theme.paper;
      const base = course.excluded ? 0.4 : 1;

      const group = new THREE.Group();
      group.position.set(point.x, point.y, zOf(course.id));
      group.userData.courseId = course.id;
      const mats = [];
      const material = (color, side) => {
        const mat = this.#track(new THREE.MeshBasicMaterial({ color, transparent: true, opacity: base, side }));
        mats.push({ mat, base });
        return mat;
      };
      const scaleFor = (thickness) => 1 + (thickness * R) / (INRADIUS[kind] * R);
      const addShell = (color, thickness, order) => {
        const shell = new THREE.Mesh(this.shapeGeometry[kind], material(color, THREE.BackSide));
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

      const mesh = new THREE.Mesh(this.shapeGeometry[kind], material(fill, THREE.FrontSide));
      mesh.userData.courseId = course.id;
      mesh.renderOrder = 3;
      group.add(mesh);
      this.nodeMeshes.push(mesh);

      if (this.mode === "3d" && this.shapeEdges[kind]) {
        const edgeMat = this.#track(new THREE.LineBasicMaterial({ color: outline, transparent: true, opacity: base }));
        mats.push({ mat: edgeMat, base });
        const lines = new THREE.LineSegments(this.shapeEdges[kind], edgeMat);
        lines.renderOrder = 4;
        group.add(lines);
      }
      group.userData.mats = mats;

      // course label: code + wrapped name, like the old Cytoscape labels (grey when unavailable)
      const bottom = INRADIUS[kind];
      const ring = course.pinned ? RING_PIN_INK : RING_INK;
      const textTone = unavailable ? statusColors.unavailable : theme.ink;
      const block = makeNameBlock(course.id, shortName(course.name), {
        color: textTone, font: theme.font, strike: course.excluded,
      });
      const nameLabel = this.#spriteFromTexture(this.#track(block.texture));
      nameLabel.renderOrder = 5;
      group.add(nameLabel);
      const rank = { scheduled: 50, passed: 30 }[status] ?? 10;
      this.labels.push({
        sprite: nameLabel, kind: "name", w: block.w, h: block.h,
        drop: (bottom + ring) * R, courseId: course.id,
        rank: rank + (kind === "triangle" ? 40 : 0) + (course.pinned ? 45 : 0),
      });
      this.nodeGroups.set(course.id, group);
      this.scene.add(group);
    }
  }

  #makeSprite(text, options) {
    return this.#spriteFromTexture(this.#track(makeLabel(text, options)));
  }

  #spriteFromTexture(texture) {
    const material = this.#track(new THREE.SpriteMaterial({
      map: texture,
      transparent: true,
      depthWrite: false,
    }));
    return new THREE.Sprite(material);
  }

  #setMode(mode, fit) {
    const previousTarget = this.controls?.target.clone();
    this.controls?.dispose();
    const width = Math.max(this.host.clientWidth, 1);
    const height = Math.max(this.host.clientHeight, 1);
    if (mode === "2d") {
      const viewHeight = Math.max(this.bounds2d.maxY - this.bounds2d.minY, 1) * FIT_PADDING;
      this.camera = new THREE.OrthographicCamera(
        -(viewHeight * width / height) / 2,
        (viewHeight * width / height) / 2,
        viewHeight / 2,
        -viewHeight / 2,
        0.1,
        50000,
      );
    } else {
      this.camera = new THREE.PerspectiveCamera(48, width / height, 0.1, 100000);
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
    this.controls.addEventListener("change", () => {
      this.#updateZoom();
      this.#render();
    });

    if (fit || !previousTarget) this.#fitCamera();
    else {
      this.controls.target.copy(previousTarget);
      this.camera.position.set(previousTarget.x, previousTarget.y, previousTarget.z + 1000);
      this.controls.update();
    }
    this.#updateZoom();
    this.#render();
  }

  // Everything that must be on screen: whole category circles, their titles and any dragged nodes.
  #contentBounds() {
    const b = { minX: Infinity, minY: Infinity, maxX: -Infinity, maxY: -Infinity };
    const grow = (x0, y0, x1, y1) => {
      b.minX = Math.min(b.minX, x0); b.maxX = Math.max(b.maxX, x1);
      b.minY = Math.min(b.minY, y0); b.maxY = Math.max(b.maxY, y1);
    };
    for (const g of this.groupLayout?.values() ?? []) {
      grow(g.x - g.radius, g.y - g.radius, g.x + g.radius, g.y + g.radius + TITLE_MARGIN);
    }
    for (const node of this.nodeGroups.values()) {
      const p = node.position;
      grow(p.x - NODE_RADIUS * 2, p.y - NODE_RADIUS * 2, p.x + NODE_RADIUS * 2, p.y + NODE_RADIUS * 2);
    }
    return Number.isFinite(b.minX) ? b : { minX: -1, minY: -1, maxX: 1, maxY: 1 };
  }

  #fitCamera() {
    if (!this.controls || !this.camera) return;
    const canvas = this.renderer.domElement;
    const aspect = canvas.clientWidth / Math.max(canvas.clientHeight, 1);

    if (this.mode === "2d") {
      const { minX, maxX, minY, maxY } = this.#contentBounds();
      const center = new THREE.Vector3((minX + maxX) / 2, (minY + maxY) / 2, 0);
      const width = Math.max(maxX - minX, 1);
      const height = Math.max(maxY - minY, 1);
      const viewWidth = Math.max(height * aspect, width) * FIT_PADDING;
      const viewHeight = viewWidth / aspect;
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
      // Smallest distance at which every category sphere fits the viewport, from an angled view.
      const spheres = this.spheres.length ? this.spheres : [{ x: 0, y: 0, z: 0, r: 100 }];
      const lo = new THREE.Vector3(Infinity, Infinity, Infinity);
      const hi = new THREE.Vector3(-Infinity, -Infinity, -Infinity);
      for (const s of spheres) {
        lo.min(new THREE.Vector3(s.x - s.r, s.y - s.r, s.z - s.r));
        hi.max(new THREE.Vector3(s.x + s.r, s.y + s.r, s.z + s.r));
      }
      const center = lo.clone().add(hi).multiplyScalar(0.5);
      const direction = new THREE.Vector3(
        Math.sin(VIEW_AZIMUTH) * Math.cos(VIEW_ELEVATION),
        Math.sin(VIEW_ELEVATION),
        Math.cos(VIEW_AZIMUTH) * Math.cos(VIEW_ELEVATION),
      );
      const tanV = Math.tan(THREE.MathUtils.degToRad(this.camera.fov / 2));
      const tanH = tanV * aspect;
      const fits = (distance) => {
        this.camera.position.copy(center).addScaledVector(direction, distance);
        this.camera.lookAt(center);
        this.camera.updateMatrixWorld(true);
        for (const s of spheres) {
          const v = new THREE.Vector3(s.x, s.y, s.z).applyMatrix4(this.camera.matrixWorldInverse);
          const depth = -v.z;
          if (depth <= s.r * 1.01) return false;
          const spread = s.r / Math.sqrt(depth * depth - s.r * s.r);
          if (Math.abs(v.x) / depth + spread > tanH / FIT_PADDING) return false;
          if (Math.abs(v.y) / depth + spread > tanV / FIT_PADDING) return false;
        }
        return true;
      };
      let near = 100;
      let far = 400000;
      for (let i = 0; i < 40; i++) {
        const mid = (near + far) / 2;
        if (fits(mid)) far = mid; else near = mid;
      }
      this.fitDistance = far;
      this.camera.position.copy(center).addScaledVector(direction, far);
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
      const viewWidth = viewHeight * width / height;
      this.camera.left = -viewWidth / 2;
      this.camera.right = viewWidth / 2;
    }
    this.camera.updateProjectionMatrix();
    this.controls?.update();
    this.#render();
  }

  #applyFocus() {
    const related = new Set();
    const predecessorEdges = new Set();
    const successorEdges = new Set();
    if (this.selected) {
      related.add(this.selected);
      this.#walk(this.selected, this.incoming, related, predecessorEdges);
      this.#walk(this.selected, this.outgoing, related, successorEdges);
    }

    this.related = related;
    for (const [id, group] of this.nodeGroups) {
      const factor = !this.selected || related.has(id) ? 1 : 0.16;
      for (const { mat, base } of group.userData.mats ?? []) mat.opacity = base * factor;
      for (const child of group.children) {
        if (child.isSprite) child.material.opacity = factor;
      }
      group.scale.setScalar(id === this.selected ? 1.18 : 1);
    }
    for (const edge of this.edgeObjects) {
      if (!this.selected) {
        edge.line.material.color.set(edge.color);
        edge.arrow.material.color.set(edge.color);
        edge.line.material.opacity = edge.opacity;
        edge.arrow.material.opacity = edge.arrowOpacity;
      } else if (predecessorEdges.has(`${edge.source}\0${edge.target}`)) {
        edge.line.material.color.set(palette().status.critical);
        edge.arrow.material.color.set(palette().status.critical);
        edge.line.material.opacity = edge.arrow.material.opacity = 1;
      } else if (successorEdges.has(`${edge.source}\0${edge.target}`)) {
        edge.line.material.color.set(palette().groups[0]);
        edge.arrow.material.color.set(palette().groups[0]);
        edge.line.material.opacity = edge.arrow.material.opacity = 1;
      } else {
        edge.line.material.opacity = edge.arrow.material.opacity = 0.06;
      }
    }
    this.#render();
  }

  #walk(id, adjacency, related, edgeSet) {
    const seen = new Set([id]);
    const queue = [id];
    for (let i = 0; i < queue.length; i++) {
      for (const next of adjacency.get(queue[i]) ?? []) {
        edgeSet.add(adjacency === this.incoming ? `${next}\0${queue[i]}` : `${queue[i]}\0${next}`);
        if (seen.has(next)) continue;
        seen.add(next);
        related.add(next);
        queue.push(next);
      }
    }
  }

  #pointerDown(event) {
    if (event.button !== 0) return;
    const id = this.#pickNode(event);
    if (id) {
      this.#cancelFocus();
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
      this.drag = { id: null, x: event.clientX, y: event.clientY, moved: false, plane: null };
    }
  }

  #pointerMove(event) {
    if (this.drag && !this.drag.id) {
      this.drag.moved ||= Math.hypot(event.clientX - this.drag.x, event.clientY - this.drag.y) > 4;
      return;
    }
    if (this.drag?.id) {
      const dx = event.clientX - this.drag.x;
      const dy = event.clientY - this.drag.y;
      if (!this.drag.moved && Math.hypot(dx, dy) > 4) {
        this.drag.moved = true;
        const node = this.nodeGroups.get(this.drag.id);
        const normal = this.camera.getWorldDirection(new THREE.Vector3());
        this.drag.plane = new THREE.Plane().setFromNormalAndCoplanarPoint(normal, node.position);
      }
      if (this.drag.moved) this.#dragNode(event);
      return;
    }

    const id = this.#pickNode(event);
    const course = id ? this.courseById.get(id) : null;
    this.renderer.domElement.title = course
      ? `${course.id} — ${course.name} | ${course.credits} TC | ${course.term ? `Term ${course.term}` : statusOf(course)}`
      : "";
  }

  #pointerUp(event) {
    if (!this.drag) return;
    const { id, moved } = this.drag;
    this.#endDrag();
    if (id && moved) this.#render();
    else if (id) this.onSelect(id);
    else if (!moved) this.onClear();
  }

  #endDrag() {
    if (this.controls) this.controls.enabled = true;
    this.drag = null;
  }

  #dragNode(event) {
    const rect = this.renderer.domElement.getBoundingClientRect();
    const point = new THREE.Vector2(
      ((event.clientX - rect.left) / rect.width) * 2 - 1,
      -((event.clientY - rect.top) / rect.height) * 2 + 1,
    );
    const raycaster = new THREE.Raycaster();
    raycaster.setFromCamera(point, this.camera);
    const world = raycaster.ray.intersectPlane(this.drag.plane, new THREE.Vector3());
    if (!world) return;

    const node = this.nodeGroups.get(this.drag.id);
    node.position.copy(world);
    const course = this.courseById.get(this.drag.id);
    this.positions.set(this.drag.id, { x: world.x, y: world.y });
    if (course) this.#rebuildConnectedEdges(this.drag.id);
    this.#render();
  }

  #rebuildConnectedEdges(id) {
    const affected = this.edgeObjects.filter((edge) => edge.source === id || edge.target === id);
    for (const edge of affected) {
      this.scene.remove(edge.line, edge.arrow);
      edge.line.geometry.dispose();
      edge.line.material.dispose();
      edge.arrow.material.dispose();
      this.resources.delete(edge.line.geometry);
      this.resources.delete(edge.line.material);
      this.resources.delete(edge.arrow.material);
    }
    this.edgeObjects = this.edgeObjects.filter((edge) => edge.source !== id && edge.target !== id);
    const zOf = (id) => this.nodeGroups.get(id)?.position.z ?? 0;
    this.#buildEdges(
      this.edges.filter((edge) => edge.source === id || edge.target === id),
      zOf,
    );
    this.#applyFocus();
  }

  #pickNode(event) {
    const rect = this.renderer.domElement.getBoundingClientRect();
    const point = new THREE.Vector2(
      ((event.clientX - rect.left) / rect.width) * 2 - 1,
      -((event.clientY - rect.top) / rect.height) * 2 + 1,
    );
    const raycaster = new THREE.Raycaster();
    raycaster.setFromCamera(point, this.camera);
    const hit = raycaster.intersectObjects(this.nodeMeshes, false)[0];
    return hit?.object.userData.courseId ?? null;
  }

  #updateZoom() {
    const zoom = this.mode === "2d"
      ? Math.round(this.camera.zoom * 100)
      : Math.round((this.fitDistance / this.camera.position.distanceTo(this.controls.target)) * 100);
    this.host.dataset.zoom = String(zoom);
    this.host.dispatchEvent(new CustomEvent("graphzoom", { detail: { zoom } }));
  }

  // Pixels per world unit at the focus point of the camera.
  #pixelsPerUnit() {
    const height = Math.max(this.renderer.domElement.clientHeight, 1);
    if (this.mode === "2d") return (height / (this.camera.top - this.camera.bottom)) * this.camera.zoom;
    const distance = this.camera.position.distanceTo(this.controls.target);
    return height / (2 * distance * Math.tan(THREE.MathUtils.degToRad(this.camera.fov / 2)));
  }

  // Pixels per world unit at a world point (orthographic: constant; perspective: depends on depth).
  #ppuAt(point, canvasHeight) {
    if (this.mode === "2d") return (canvasHeight / (this.camera.top - this.camera.bottom)) * this.camera.zoom;
    const depth = -point.clone().applyMatrix4(this.camera.matrixWorldInverse).z;
    return depth > 1 ? canvasHeight / (2 * depth * Math.tan(THREE.MathUtils.degToRad(this.camera.fov / 2))) : 0;
  }

  // Category titles always show. Course labels keep a readable on-screen size (enlarged when zoomed
  // out), and when they would overlap, the more important one wins: related to the selection,
  // pinned, critical, scheduled, passed, then the rest. Hidden labels return as you zoom in.
  #updateLabels() {
    if (!this.camera || !this.controls || !this.labels.length) return;
    this.camera.updateMatrixWorld();
    const canvas = this.renderer.domElement;
    const width = Math.max(canvas.clientWidth, 1);
    const height = Math.max(canvas.clientHeight, 1);
    const point = new THREE.Vector3();
    const placed = [];
    const screenRect = (world, ppu, w, h) => {
      point.copy(world).project(this.camera);
      const cx = (point.x * 0.5 + 0.5) * width;
      const cy = (-point.y * 0.5 + 0.5) * height;
      return { x0: cx - (w * ppu) / 2, x1: cx + (w * ppu) / 2, y0: cy - (h * ppu) / 2, y1: cy + (h * ppu) / 2 };
    };
    const hits = (r) => placed.some((o) => r.x0 < o.x1 + 3 && r.x1 > o.x0 - 3 && r.y0 < o.y1 + 3 && r.y1 > o.y0 - 3);

    for (const label of this.labels) {
      if (label.kind !== "group") continue;
      const ppu = this.#ppuAt(label.anchor, height);
      const s = ppu > 0 ? clamp(label.target / (label.h * ppu), 0.6, Math.max(0.6, label.cap)) : 1;
      label.sprite.scale.set(label.w * s, label.h * s, 1);
      label.sprite.position.copy(label.anchor);
      label.sprite.visible = ppu > 0;
      if (ppu > 0) placed.push(screenRect(label.anchor, ppu, label.w * s, label.h * s));
    }

    const candidates = [];
    for (const label of this.labels) {
      if (label.kind !== "name") continue;
      const group = this.nodeGroups.get(label.courseId);
      if (!group) { label.sprite.visible = false; continue; }
      const ppu = this.#ppuAt(group.position, height);
      const s = ppu > 0 ? clamp(NAME_TARGET_PX / (NAME_FONT * ppu), 1, NAME_MAX_BOOST) : 1;
      const w = label.w * s;
      const h = label.h * s;
      label.sprite.scale.set(w, h, 1);
      label.sprite.position.set(0, -(label.drop + 8 + h / 2), 0);
      const readable = ppu > 0 && NAME_FONT * ppu * s >= NAME_MIN_PX;
      let rank = label.rank;
      if (this.selected && this.related?.has(label.courseId)) rank += 100;
      const world = group.position.clone();
      world.y += label.sprite.position.y * group.scale.y;
      candidates.push({ label, ppu, w, h, rank, world, readable });
    }
    candidates.sort((a, b) => b.rank - a.rank);
    for (const c of candidates) {
      if (!c.readable) { c.label.sprite.visible = false; continue; }
      const rect = screenRect(c.world, c.ppu, c.w, c.h);
      const onScreen = rect.x1 > 0 && rect.x0 < width && rect.y1 > 0 && rect.y0 < height;
      if (!onScreen || hits(rect)) { c.label.sprite.visible = false; continue; }
      c.label.sprite.visible = true;
      placed.push(rect);
    }
  }

  #render() {
    if (!this.renderer || !this.camera) return;
    this.#updateLabels();
    this.renderer.render(this.scene, this.camera);
  }

  #cancelFocus() {
    if (this.focusFrame) cancelAnimationFrame(this.focusFrame);
    this.focusFrame = 0;
  }
}
