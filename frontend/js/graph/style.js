import { STATUS_COLORS } from "../config.js";

export function buildStyle() {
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
    { selector: ".dim", style: { opacity: 0.12 } },
    { selector: "node.dim", style: { "underlay-opacity": 0 } },
    { selector: "node.hl", style: { opacity: 1, "border-width": 5 } },
    { selector: "edge.hl", style: { "line-color": "#3157d5", "target-arrow-color": "#3157d5", width: 4, opacity: 1 } },
    { selector: "edge.up", style: { "line-color": "#d54a7a", "target-arrow-color": "#d54a7a", width: 4, opacity: 1 } },
  ];
}
