"use client";

/**
 * Cytoscape + fcose registration, palette tokens, style and layout for the answer's graph
 * (`GraphView`).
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
  bgNode: "#ffffff",
  bgNodeSeed: "#f1eff8", //    graph-bg
  borderNode: "#aab2bb", //    rule-input
  borderSeed: "#5a4e8c", //    graph violet
  accent: "#5a4e8c",
  accentStrong: "#3f3570",
  textNode: "#343a40", //      ink-2
  textSeed: "#1d2125", //      ink
  outline: "#f6f7f8", //       ground, so labels stay legible over lines
  edge: "#c3c9d0",
  edgeArrow: "#8f98a2",
  inferred: "#81631a",
  inferredLine: "#b8963e", //  --wf-inferred-line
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
      color: CY_COLORS.textSeed,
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

export function fcoseOptions(animate: boolean): cytoscape.LayoutOptions {
  const reduce =
    typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
  const shouldAnimate = animate && !reduce;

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
