"use client";

/**
 * Shared Cytoscape + fcose registration, palette tokens, and styles used by both the inline
 * answer subgraph (`GraphView`) and the full-graph explorer modal (`GlobalGraphExplorer`).
 */

import cytoscape from "cytoscape";
import fcose from "cytoscape-fcose";

let fcoseRegistered = false;
export function ensureFcose(): void {
  if (fcoseRegistered) return;
  try {
    cytoscape.use(fcose);
    fcoseRegistered = true;
  } catch {
    /* already registered under HMR */
  }
}

// Cytoscape paints to canvas and can't read CSS variables — mirror the design tokens here.
export const CY_COLORS = {
  bgNode: "#1c2f3b",
  bgNodeSeed: "#103a48",
  borderNode: "rgba(255,255,255,0.18)",
  borderSeed: "rgba(87,179,209,0.55)",
  accent: "#57b3d1",
  accentStrong: "#8fd1e4",
  textNode: "#cbd5e1",
  textSeed: "#dbe4ee",
  outline: "#00050a",
  edge: "rgba(255,255,255,0.16)",
  edgeArrow: "rgba(255,255,255,0.30)",
  inferred: "#f3bd5e",
  inferredLine: "rgba(243,189,94,0.5)",
} as const;

export const SUBGRAPH_CY_STYLE = ([
  {
    selector: "node",
    style: {
      "background-color": CY_COLORS.bgNode,
      "border-width": 1.5,
      "border-color": CY_COLORS.borderNode,
      width: "mapData(deg, 1, 10, 16, 40)",
      height: "mapData(deg, 1, 10, 16, 40)",
      label: "",
      color: CY_COLORS.textNode,
      "font-size": 9,
      "font-weight": 600,
      "text-valign": "bottom",
      "text-halign": "center",
      "text-margin-y": 5,
      "text-wrap": "ellipsis",
      "text-max-width": "104px",
      "text-outline-width": 2.6,
      "text-outline-color": CY_COLORS.outline,
      "min-zoomed-font-size": 7,
      "transition-property": "background-color, border-color, opacity, width, height",
      "transition-duration": 180,
    },
  },
  {
    selector: "node.seed",
    style: {
      "background-color": CY_COLORS.bgNodeSeed,
      "border-color": CY_COLORS.borderSeed,
      color: CY_COLORS.textSeed,
    },
  },
  {
    selector: "node.lbl, node:selected, node.pulse, node.showlabel",
    style: { label: "data(label)" },
  },
  {
    selector: "node:selected",
    style: {
      "background-color": CY_COLORS.accent,
      "border-color": CY_COLORS.accentStrong,
      "border-width": 3,
      color: "#f6f9fc",
      "text-outline-color": CY_COLORS.outline,
      "z-index": 999,
    },
  },
  { selector: "node.faded", style: { opacity: 0.16 } },
  {
    selector: "node.pulse",
    style: {
      opacity: 1,
      "border-color": CY_COLORS.accentStrong,
      "border-width": 3,
      "overlay-color": CY_COLORS.accent,
      "overlay-opacity": 0.28,
      "overlay-padding": 7,
      "z-index": 1000,
    },
  },
  {
    selector: "edge",
    style: {
      width: 1.5,
      "line-color": CY_COLORS.edge,
      "target-arrow-color": CY_COLORS.edgeArrow,
      "target-arrow-shape": "triangle",
      "arrow-scale": 0.85,
      "curve-style": "bezier",
      opacity: 0.85,
      "transition-property": "line-color, opacity, width",
      "transition-duration": 180,
    },
  },
  {
    selector: 'edge[confidence = "INFERRED"]',
    style: {
      "line-style": "dashed",
      "line-color": CY_COLORS.inferredLine,
      "target-arrow-color": CY_COLORS.inferred,
      opacity: 0.6,
    },
  },
  {
    selector: "edge.hl",
    style: {
      "line-color": CY_COLORS.accent,
      "target-arrow-color": CY_COLORS.accent,
      width: 2.4,
      opacity: 1,
      "z-index": 998,
    },
  },
  {
    selector: 'edge[confidence = "INFERRED"].hl',
    style: { "line-color": CY_COLORS.inferred, "target-arrow-color": CY_COLORS.inferred },
  },
  { selector: "edge.faded", style: { opacity: 0.07 } },
] as unknown) as cytoscape.StylesheetJson;

export const GLOBAL_CY_STYLE = ([
  {
    selector: "node",
    style: {
      "background-color": "data(color)",
      "border-width": 1.5,
      "border-color": "rgba(2, 8, 19, 0.9)",
      width: "mapData(deg, 0, 14, 12, 36)",
      height: "mapData(deg, 0, 14, 12, 36)",
      label: "",
      color: "#e2e8f0",
      "font-size": 9,
      "font-weight": 600,
      "text-valign": "bottom",
      "text-halign": "center",
      "text-margin-y": 4,
      "text-wrap": "ellipsis",
      "text-max-width": "110px",
      "text-outline-width": 2.5,
      "text-outline-color": CY_COLORS.outline,
      "min-zoomed-font-size": 6,
      "transition-property": "opacity, border-color, border-width",
      "transition-duration": 150,
    },
  },
  {
    selector: "node.hub, node:selected, node.showlabel",
    style: { label: "data(label)" },
  },
  {
    selector: "node:selected",
    style: {
      "border-color": CY_COLORS.accentStrong,
      "border-width": 3,
      "overlay-color": CY_COLORS.accent,
      "overlay-opacity": 0.25,
      "overlay-padding": 6,
      "z-index": 999,
    },
  },
  { selector: "node.faded", style: { opacity: 0.14 } },
  { selector: "node.hidden", style: { display: "none" } },
  {
    selector: "edge",
    style: {
      width: 1.1,
      "line-color": "rgba(255,255,255,0.12)",
      "curve-style": "straight",
      opacity: 0.8,
      "transition-property": "line-color, opacity, width",
      "transition-duration": 150,
    },
  },
  {
    selector: 'edge[confidence = "INFERRED"]',
    style: {
      "line-style": "dashed",
      "line-color": CY_COLORS.inferredLine,
      opacity: 0.55,
    },
  },
  {
    selector: "edge.hl",
    style: {
      "line-color": CY_COLORS.accent,
      width: 2.2,
      opacity: 1,
      "z-index": 998,
    },
  },
  {
    selector: 'edge[confidence = "INFERRED"].hl',
    style: { "line-color": CY_COLORS.inferred },
  },
  { selector: "edge.faded", style: { opacity: 0.05 } },
  { selector: "edge.hidden", style: { display: "none" } },
] as unknown) as cytoscape.StylesheetJson;

export function fcoseOptions(mode: "subgraph" | "global", animate: boolean): cytoscape.LayoutOptions {
  const reduce =
    typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
  const shouldAnimate = animate && !reduce;

  if (mode === "global") {
    return {
      name: "fcose",
      animate: shouldAnimate,
      animationDuration: 300,
      fit: true,
      padding: 40,
      nodeSeparation: 75,
      idealEdgeLength: 85,
      nodeRepulsion: 5500,
      gravity: 0.35,
      quality: "default",
      randomize: true,
    } as unknown as cytoscape.LayoutOptions;
  }

  return {
    name: "fcose",
    animate: shouldAnimate,
    animationDuration: 360,
    fit: true,
    padding: 36,
    nodeSeparation: 95,
    idealEdgeLength: 95,
    nodeRepulsion: 6500,
    gravity: 0.28,
    quality: "default",
    randomize: true,
  } as unknown as cytoscape.LayoutOptions;
}
