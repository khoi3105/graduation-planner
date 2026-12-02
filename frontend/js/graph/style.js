import { getCssTheme, palette } from "../theme.js";

// Mirrors the palette in themes/bauhaus.css (Cytoscape cannot read CSS variables).
const INK = "#111111";
const PAPER = "#ffffff";
const BLUE = "#1a4fd6";
const RED = "#d92b2b";
// Same stack as --font-ui in themes/bauhaus.css.
const FONT = 'Mali, "Comic Sans MS", "Comic Sans", ui-sans-serif, "Segoe UI", -apple-system, BlinkMacSystemFont, sans-serif';

function bauhausStyle() {
  const STATUS_COLORS = palette().status;
  return [
    // Node shape and fill follow the "Course status" legend.
    { selector: "node", style: {
      shape: "rectangle", width: 110, height: 110, "background-color": PAPER,
      "border-width": 6, "border-color": INK,
      label: "data(label)",
      "text-wrap": "wrap", "text-max-width": 240, "text-valign": "bottom", "text-halign": "center", "text-margin-y": 10,
      "font-family": FONT, "font-size": 22, "font-weight": 700, color: INK, "min-zoomed-font-size": 7,
      "text-background-color": PAPER, "text-background-opacity": 0.9, "text-background-padding": 3, "text-background-shape": "rectangle",
      opacity: 1,
      "transition-property": "opacity, border-width, border-color", "transition-duration": "0.22s", "transition-timing-function": "ease-out" } },
    { selector: 'node[status = "passed"]', style: { "background-color": STATUS_COLORS.passed } },
    { selector: 'node[status = "scheduled"]', style: { shape: "ellipse", width: 120, height: 120, "background-color": STATUS_COLORS.scheduled } },
    { selector: 'node[status = "unavailable"]', style: { "background-color": STATUS_COLORS.unavailable, "border-color": STATUS_COLORS.unavailable } },
    { selector: "node[critical = 1][passed = 0]", style: {
      shape: "triangle", width: 140, height: 126, "background-color": STATUS_COLORS.critical } },
    { selector: "node:parent", style: {
      shape: "ellipse", "background-color": "data(color)", "background-opacity": 0.1,
      "border-width": 5, "border-color": "data(color)", "border-opacity": 1,
      padding: 40,
      label: (node) => String(node.data("label")).toUpperCase(),
      "text-valign": "top", "text-halign": "center", "text-margin-y": -12,
      "font-size": 40, "font-weight": 700, color: PAPER, "text-max-width": 600,
      "text-background-color": INK, "text-background-opacity": 1, "text-background-padding": 10,
      "min-zoomed-font-size": 0 } },
    { selector: "edge", style: {
      width: 3, "line-color": INK, "target-arrow-color": INK, "target-arrow-shape": "triangle",
      "curve-style": "bezier", opacity: 0.55,
      "transition-property": "opacity, line-color, target-arrow-color", "transition-duration": "0.22s", "transition-timing-function": "ease-out" } },
    { selector: "edge.moving", style: { "curve-style": "haystack", "haystack-radius": 0, "target-arrow-shape": "none", width: 2.5 } },
    { selector: "edge.cull", style: { display: "none" } },
    { selector: "node[pinned = 1]", style: { "border-style": "double", "border-width": 12, "border-color": BLUE } },
    { selector: "node[excluded = 1]", style: { "border-style": "dashed", "border-color": RED, opacity: 0.4 } },
    { selector: ".dim", style: { opacity: 0.18 } },
    { selector: "node.hl", style: { opacity: 1, "border-width": 10 } },
    { selector: "edge.hl", style: { "line-color": BLUE, "target-arrow-color": BLUE, width: 6, opacity: 1 } },
    { selector: "edge.up", style: { "line-color": RED, "target-arrow-color": RED, width: 6, opacity: 1 } },
  ];
}

function regularStyle() {
  const STATUS_COLORS = palette().status;
  return [
    { selector: "node", style: {
      shape: "ellipse", width: 120, height: 120, "background-color": "#fff",
      "border-width": 8, "border-color": "data(statusColor)",
      "underlay-shape": "ellipse", "underlay-color": STATUS_COLORS.critical, "underlay-opacity": "data(critical)", "underlay-padding": 8,
      label: "data(label)",
      "text-wrap": "wrap", "text-max-width": 220, "text-valign": "bottom", "text-halign": "center", "text-margin-y": 10,
      "font-family": "Inter, 'Segoe UI', 'Noto Sans', 'DejaVu Sans', Arial, sans-serif",
      "font-size": 17, "font-weight": 700, color: "#17213c", "min-zoomed-font-size": 7,
      "text-background-color": "#fff", "text-background-opacity": 0.85, "text-background-padding": 3, "text-background-shape": "round-rectangle",
      opacity: 0.55,
      "transition-property": "opacity, border-width, border-color, underlay-opacity", "transition-duration": "0.22s", "transition-timing-function": "ease-out" } },
    { selector: "node:parent", style: {
      shape: "ellipse", "background-color": "data(color)", "background-opacity": 0.07,
      "border-width": 2, "border-color": "data(color)", "border-opacity": 0.5,
      "underlay-opacity": 0, padding: 40,
      label: "data(label)", "text-valign": "top", "text-halign": "center", "text-margin-y": -12,
      "font-size": 34, "font-weight": 900, color: "data(color)", opacity: 1,
      "text-background-opacity": 0, "min-zoomed-font-size": 0 } },
    { selector: "node[scheduled = 1]", style: { opacity: 1 } },
    { selector: "node[passed = 1]", style: { "background-color": "#e3f6ec", opacity: 1 } },
    { selector: "edge", style: {
      width: 2, "line-color": STATUS_COLORS.unavailable, "target-arrow-color": STATUS_COLORS.unavailable, "target-arrow-shape": "triangle",
      "curve-style": "bezier", opacity: 0.6,
      "transition-property": "opacity, line-color, target-arrow-color", "transition-duration": "0.22s", "transition-timing-function": "ease-out" } },
    { selector: "edge.moving", style: { "curve-style": "haystack", "haystack-radius": 0, "target-arrow-shape": "none", width: 1.5 } },
    { selector: "edge.cull", style: { display: "none" } },
    { selector: "node[pinned = 1]", style: { "border-style": "double", "border-width": 12, "border-color": "#3157d5" } },
    { selector: "node[excluded = 1]", style: { "border-style": "dashed", "border-color": "#d54a7a", opacity: 0.4 } },
    { selector: ".dim", style: { opacity: 0.12 } },
    { selector: "node.dim", style: { "underlay-opacity": 0 } },
    { selector: "node.hl", style: { opacity: 1, "border-width": 5 } },
    { selector: "edge.hl", style: { "line-color": "#3157d5", "target-arrow-color": "#3157d5", width: 4, opacity: 1 } },
    { selector: "edge.up", style: { "line-color": "#d54a7a", "target-arrow-color": "#d54a7a", width: 4, opacity: 1 } },
  ];
}

/** Cytoscape stylesheet for the active theme. Built each time the graph opens. */
export function buildStyle() {
  return getCssTheme() === "regular" ? regularStyle() : bauhausStyle();
}
