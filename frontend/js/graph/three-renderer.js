import * as THREE from "../../vendor/three/three.module.js";
import { OrbitControls } from "../../vendor/three/OrbitControls.js";
import { GRAPH, REDUCED_MOTION } from "../config.js";
import { groupOf, shortName, statusOf } from "../model.js";
import { palette } from "../theme.js";
import { layoutCategories, prerequisiteDepths } from "./layout.js";

const NODE_RADIUS = 48;
const FIT_PADDING = 1.03;
const SPREAD_3D = 1.45;        // pushes the category clusters apart in 3D
const DEPTH_STEP_3D = 260;     // prerequisite levels sit this far apart on the depth axis
const VIEW_AZIMUTH = 0.5;      // default 3D viewing angle, so depth is visible straight away
const VIEW_ELEVATION = 0.32;
const clamp = (value, min, max) => Math.min(max, Math.max(min, value));

function labelTheme() {
  const root = getComputedStyle(document.documentElement);
  const read = (name, fallback) => root.getPropertyValue(name).trim() || fallback;
  return {
    ink: read("--ink", "#17213c"),
    paper: read("--paper", "#ffffff"),
    font: getComputedStyle(document.body).fontFamily || "sans-serif",
    round: document.documentElement.dataset.theme === "regular",
  };
}

// One line of text on a themed plate (theme font, ink border, square in Bauhaus / rounded in Regular).
function makeLabel(text, { color, background, border, font, round, width = 300, height = 80, weight = 800 }) {
  const canvas = document.createElement("canvas");
  canvas.width = width * 2;
  canvas.height = height * 2;
  const context = canvas.getContext("2d");
  context.scale(2, 2);
  const inset = 3;
  context.beginPath();
  if (round && context.roundRect) context.roundRect(inset, inset, width - 2 * inset, height - 2 * inset, height * 0.28);
  else context.rect(inset, inset, width - 2 * inset, height - 2 * inset);
  context.fillStyle = background;
  context.fill();
  context.strokeStyle = border;
  context.lineWidth = 4;
  context.stroke();
  context.fillStyle = color;
  context.font = `${weight} ${Math.round(height * 0.56)}px ${font}`;
  context.textAlign = "center";
  context.textBaseline = "middle";
  context.fillText(String(text), width / 2, height / 2 + 2, width - 20);

  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = 4;
  return texture;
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
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.5));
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

    this.nodeGeometry = this.#track(new THREE.SphereGeometry(NODE_RADIUS, 20, 14));
    this.arrowGeometry = this.#track(new THREE.ConeGeometry(8, 24, 10));
    this.statusRingGeometry = this.#track(new THREE.RingGeometry(NODE_RADIUS + 2, NODE_RADIUS + 5, 32));
    this.criticalRingGeometry = this.#track(new THREE.RingGeometry(NODE_RADIUS + 8, NODE_RADIUS + 12, 32));
    this.pinRingGeometry = this.#track(new THREE.RingGeometry(NODE_RADIUS + 15, NODE_RADIUS + 19, 32));
    this.#buildGroups(groups, zOf);
    this.#buildEdges(data.edges, zOf);
    this.#buildNodes(data.courses, zOf);
    this.#applyFocus();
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
    for (const [groupId, group] of groups) {
      const memberIds = [...this.courseById.values()]
        .filter((course) => groupOf(course) === groupId)
        .map((course) => course.id);
      const zValues = memberIds.map(zOf);
      const centerZ = zValues.length ? zValues.reduce((sum, z) => sum + z, 0) / zValues.length : 0;
      const color = colors[this.groups.ids.indexOf(groupId) % colors.length];
      const sphereRadius = this.mode === "3d"
        ? Math.max(group.radius * 0.5, ...memberIds.map((id) => {
          const n = this.positions.get(id);
          return n ? Math.hypot(n.x - group.x, n.y - group.y, zOf(id) - centerZ) : 0;
        })) + NODE_RADIUS * 1.6
        : group.radius;
      if (this.mode === "3d") this.spheres.push({ x: group.x, y: group.y, z: centerZ, r: sphereRadius });
      const geometry = this.#track(
        this.mode === "3d"
          ? new THREE.SphereGeometry(sphereRadius, 36, 24)
          : new THREE.CircleGeometry(group.radius, 48),
      );
      const material = this.#track(new THREE.MeshBasicMaterial({
        color,
        transparent: true,
        opacity: this.mode === "3d" ? 0.08 : 0.1,
        wireframe: this.mode === "3d",
        side: THREE.DoubleSide,
        depthWrite: false,
      }));
      const mesh = new THREE.Mesh(geometry, material);
      mesh.position.set(group.x, group.y, centerZ - (this.mode === "2d" ? 2 : 0));
      this.scene.add(mesh);

    }
  }

  #buildEdges(edges, zOf) {
    const edgeColor = getComputedStyle(document.documentElement).getPropertyValue("--muted").trim() || "#7b8498";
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

      const startPoint = new THREE.Vector3(start.x, start.y, zOf(edge.source));
      const endPoint = new THREE.Vector3(end.x, end.y, zOf(edge.target));
      const direction = endPoint.clone().sub(startPoint);
      if (direction.lengthSq() < 1) direction.set(1, 0, 0);
      direction.normalize();
      const from = startPoint.clone().addScaledVector(direction, NODE_RADIUS);
      const to = endPoint.clone().addScaledVector(direction, -NODE_RADIUS);
      const offset = ((index % 5) - 2) * 14;
      const control = from.clone().add(to).multiplyScalar(0.5);
      const xy = new THREE.Vector2(to.x - from.x, to.y - from.y);
      if (xy.lengthSq() > 0) {
        xy.normalize();
        control.x -= xy.y * offset;
        control.y += xy.x * offset;
      }
      const curve = new THREE.QuadraticBezierCurve3(from, control, to);
      const geometry = this.#track(new THREE.TubeGeometry(curve, 16, 1.8, 5, false));
      const material = this.#track(new THREE.MeshBasicMaterial({
        color,
        transparent: true,
        opacity: touchesUnavailable ? 0.9 : 0.58,
        depthWrite: false,
      }));
      const line = new THREE.Mesh(geometry, material);
      const arrow = new THREE.Mesh(
        this.arrowGeometry,
        this.#track(new THREE.MeshBasicMaterial({
          color,
          transparent: true,
          opacity: touchesUnavailable ? 1 : 0.75,
          depthWrite: false,
        })),
      );
      const tangent = curve.getTangentAt(0.96).normalize();
      arrow.position.copy(curve.getPointAt(0.96));
      arrow.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), tangent);
      this.scene.add(line, arrow);
      this.edgeObjects.push({
        source: edge.source,
        target: edge.target,
        line,
        arrow,
        color,
        opacity: touchesUnavailable ? 0.9 : 0.58,
        arrowOpacity: touchesUnavailable ? 1 : 0.75,
      });
    }
  }

  #buildNodes(courses, zOf) {
    const colors = palette().groups;
    const ink = getComputedStyle(document.documentElement).getPropertyValue("--ink").trim() || "#17213c";
    const blue = colors[0];
    const criticalColor = palette().status.critical;
    for (const course of courses) {
      const point = this.positions.get(course.id);
      if (!point) continue;
      const status = statusOf(course);
      const statusColor = palette().status[status];
      const group = new THREE.Group();
      group.position.set(point.x, point.y, zOf(course.id));
      group.userData.courseId = course.id;

      const mesh = new THREE.Mesh(
        this.nodeGeometry,
        this.#track(new THREE.MeshBasicMaterial({
          color: status === "passed" || status === "scheduled" ? statusColor : "#ffffff",
          transparent: true,
          opacity: course.excluded ? 0.4 : 1,
        })),
      );
      mesh.userData.courseId = course.id;
      group.add(mesh);
      this.nodeMeshes.push(mesh);

      const statusRing = new THREE.Mesh(
        this.statusRingGeometry,
        this.#track(new THREE.MeshBasicMaterial({ color: statusColor, side: THREE.DoubleSide })),
      );
      statusRing.position.z = 1;
      group.add(statusRing);
      if (course.critical) {
        const ring = new THREE.Mesh(
          this.criticalRingGeometry,
          this.#track(new THREE.MeshBasicMaterial({ color: criticalColor, side: THREE.DoubleSide })),
        );
        ring.position.z = 2;
        group.add(ring);
      }
      if (course.pinned) {
        const ring = new THREE.Mesh(
          this.pinRingGeometry,
          this.#track(new THREE.MeshBasicMaterial({ color: blue, side: THREE.DoubleSide })),
        );
        ring.position.z = 4;
        group.add(ring);
      }

      const theme = labelTheme();
      const plate = { color: theme.ink, background: theme.paper, border: theme.ink, font: theme.font, round: theme.round };
      const nameLabel = this.#makeSprite(shortName(course.name), { ...plate, width: 640, height: 80, weight: 700 });
      group.add(nameLabel);
      this.labels.push({ sprite: nameLabel, kind: "name", w: 320, h: 40, target: 14, courseId: course.id });
      this.nodeGroups.set(course.id, group);
      this.scene.add(group);
    }
  }

  #makeSprite(text, options) {
    const texture = this.#track(makeLabel(text, options));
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
    for (const g of this.groupLayout?.values() ?? []) grow(g.x - g.radius, g.y - g.radius, g.x + g.radius, g.y + g.radius);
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

    for (const [id, group] of this.nodeGroups) {
      const mesh = group.children.find((child) => child.userData.courseId === id);
      if (!mesh) continue;
      mesh.material.opacity = !this.selected || related.has(id) ? 1 : 0.16;
      group.scale.setScalar(id === this.selected ? 1.12 : 1);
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
        edge.line.material.opacity = edge.arrow.material.opacity = 0.05;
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
    for (const child of node.children) {
      if (child.userData.courseId) child.position.set(0, 0, 0);
    }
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

  // Course names remain the primary node label while scaling down to reduce overlap at graph fit.
  #updateLabels() {
    if (!this.camera || !this.controls || !this.labels.length) return;
    const ppu = this.#pixelsPerUnit();
    const scaleOf = (label) => clamp(label.target / (label.h * ppu), 0.25, 1.2);
    for (const label of this.labels) {
      const s = scaleOf(label);
      label.sprite.scale.set(label.w * s, label.h * s, 1);
      label.sprite.position.set(0, -(NODE_RADIUS + 6 + (label.h * s) / 2), 0);
      label.sprite.visible = true;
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
