// One place for every tunable number and constant.

export const Phase = Object.freeze({
  CATEGORIES: "categories",
  TERMS: "terms",
  GRAPH: "graph",
});

export const PHASE_HINTS = Object.freeze({
  [Phase.CATEGORIES]: "Categories · scroll to the top for terms · drag right for graph",
  [Phase.TERMS]: "Terms · scroll down for categories · drag right for graph",
  [Phase.GRAPH]: "",
});

export const REDUCED_MOTION = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

// Overscroll / drag gestures that switch phase.
export const GESTURE = Object.freeze({
  pullThreshold: 700,   // wheel/touch distance needed to break through
  touchGain: 2.5,       // finger/mouse travel -> pull distance
  maxOffsetPx: 140,     // how far the canvas follows the pull
  maxShrink: 0.04,
  releaseDelayMs: 350,  // let go -> snap back
  dragStartPx: 10,
  edgeTolerancePx: 2,
});

export const REVEAL = Object.freeze({
  threshold: 0.08,
  rootMargin: "0px 0px -8% 0px",
  staggerSlots: 8,
  staggerMs: 45,
});

export const GRAPH = Object.freeze({
  minZoom: 0.1,
  maxZoom: 2,
  wheelSensitivity: 0.12,
  lodZoom: 0.3,            // below this, edges are hidden and nodes stop floating
  focusMinZoom: 0.6,
  fitPadding: 80,
  cullMarginX: 110,
  cullMarginY: 32,
  keepVisibleMargin: 80,
  moveSettleMs: 160,
  revealFallbackMs: 400,
  floatStartDelayMs: 500,
  zoomInFactor: 1.3,
  zoomOutFactor: 0.77,
  wheelZoomMouse: 0.0015,
  wheelZoomPinch: 0.01,
  glideMs: 450,
  zoomGlideMs: 300,
  layout: {
    ringStep: 170,   // arc length reserved per node on a ring
    firstRing: 150,
    ringGap: 190,
    blockPad: 150,   // space around a category circle
    blockGap: 60,
    aspect: 1.2,     // target width/height of the packed layout
  },
});

// Floating-node animation.
export const FLOAT = Object.freeze({
  frameMs: 33,
  maxDtMs: 100,
  speedEaseMs: 160,
  ampEaseMs: 600,
  followMs: 120,
  cullMargin: 150,
  radiusBase: 5,
  radiusStep: 2,
  radiusVariants: 4,
  baseSpeed: 0.00035,
  speedStep: 0.00005,
  speedVariants: 5,
  phaseStep: 1.7,
  minSpeed: 0.01,
});

export const GROUP_COLORS = ["#1a4fd6", "#d92b2b", "#f0a800", "#111111", "#6b6b69", "#0f2f80", "#8c1c1c", "#8a6d00"];

export const STATUS_COLORS = Object.freeze({
  passed: "#1a4fd6",
  scheduled: "#f0a800",
  unselected: "#111111",
  unavailable: "#6b6b69",
  critical: "#d92b2b",
});

export const STATUS_LABELS = Object.freeze({
  passed: "Passed",
  scheduled: "Scheduled",
  unselected: "Not selected",
  unavailable: "Unavailable",
});

export const CATEGORY_LABELS = Object.freeze({
  DAI_CUONG: "DAI CUONG",
  CO_SO_NGANH: "CO SO NGANH",
  CHUYEN_NGANH: "CHUYEN NGANH",
  "TỰ_CHỌN": "TU CHON",
});
