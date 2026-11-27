/**
 * Pure knowledge-graph types, community metadata, and subgraph query functions.
 *
 * Zero React or browser dependencies — directly testable in Node and shared across
 * `GraphStore`, `GraphView`, `GlobalGraphExplorer`, `EntityView`, and `AnswerPane`.
 */

import type { Association, Claim, Confidence } from "./contract";
import { citationA, citationB } from "./contract";

export interface GraphNode {
  id: string;
  label?: string;
  community?: number;
  file_type?: string;
  source_file?: string;
}

export interface GraphLink {
  source: string;
  target: string;
  relation?: string;
  confidence?: Confidence;
  source_file?: string;
  source_location?: string | null;
}

export interface GraphJson {
  nodes: GraphNode[];
  links: GraphLink[];
}

export interface NodeMeta {
  label: string;
  community: number;
  file_type?: string;
  source_file?: string;
}

/** Single source of truth for Leiden community display names. */
export const COMMUNITY_NAMES: Record<number, string> = {
  0: "Peskas Platform & Scaling",
  1: "Digital Transformation Accelerator",
  2: "SSF Data Harmonization Framework",
  3: "WIO Harmonized Catch/Effort Data",
  4: "FASA Global Scaling",
  5: "FASA Feed Formulation",
  6: "Timor-Leste Nutrition RCT",
  7: "PondCube Water-Quality Data",
  8: "CGIAR Data Ecosystem & FAIR",
  9: "General Knowledge",
};

/** Single source of truth for community palette colors (aligned with WorldFish tokens). */
export const COMMUNITY_COLORS: readonly string[] = [
  "#508fda", // 0: Peskas Platform & Scaling
  "#f28e2b", // 1: Digital Transformation Accelerator
  "#e15759", // 2: SSF Data Harmonization Framework
  "#76b7b2", // 3: WIO Harmonized Catch/Effort Data
  "#edc948", // 4: FASA Global Scaling
  "#d4b43a", // 5: FASA Feed Formulation
  "#b07aa1", // 6: Timor-Leste Nutrition RCT
  "#ff9da7", // 7: PondCube Water-Quality Data
  "#9c755f", // 8: CGIAR Data Ecosystem & FAIR
  "#8d99ae", // 9: General Knowledge
];

export function communityName(id: number): string {
  return COMMUNITY_NAMES[id] ?? `Community ${id}`;
}

export function communityColor(id: number): string {
  const idx = Math.abs(id) % COMMUNITY_COLORS.length;
  return COMMUNITY_COLORS[idx] ?? "#8d99ae";
}

/** Build a fast id → metadata lookup table from a parsed `graph.json`. */
export function buildNodeMeta(graph: GraphJson | null): Map<string, NodeMeta> {
  const map = new Map<string, NodeMeta>();
  graph?.nodes?.forEach((n) => {
    map.set(n.id, {
      label: n.label || prettifyId(n.id),
      community: typeof n.community === "number" ? n.community : 9,
      file_type: n.file_type,
      source_file: n.source_file,
    });
  });
  return map;
}

/** Compute undirected degree for every node in a `GraphJson`. */
export function computeDegrees(graph: GraphJson | null): Map<string, number> {
  const deg = new Map<string, number>();
  if (!graph) return deg;
  for (const n of graph.nodes) deg.set(n.id, 0);
  for (const l of graph.links) {
    deg.set(l.source, (deg.get(l.source) ?? 0) + 1);
    deg.set(l.target, (deg.get(l.target) ?? 0) + 1);
  }
  return deg;
}

/** A readable fallback label when graph.json hasn't loaded (or a node is missing from it). */
export function prettifyId(id: string): string {
  const s = id
    .replace(/^(shared_|ssf_research_|peskas_|data_harmonization_|fasa_|dta_)/, "")
    .replace(/_/g, " ")
    .trim();
  return s ? s.charAt(0).toUpperCase() + s.slice(1) : id;
}

export interface SubEdge {
  id: string;
  source: string;
  target: string;
  relation: string;
  confidence: Confidence;
  source_file?: string;
}

/**
 * The relevant subgraph for an answer: exactly the nodes and edges in its `associations` payload.
 */
export function subgraphFromAssociations(associations: Association[]): {
  nodeIds: Set<string>;
  edges: SubEdge[];
} {
  const nodeIds = new Set<string>();
  const edges: SubEdge[] = [];
  associations.forEach((a, i) => {
    if (!a.source || !a.target) return;
    nodeIds.add(a.source);
    nodeIds.add(a.target);
    edges.push({
      id: `e${i}:${a.source}->${a.target}:${a.relation || "related"}`,
      source: a.source,
      target: a.target,
      relation: a.relation || "related",
      confidence: a.confidence || "EXTRACTED",
      source_file: a.source_file,
    });
  });
  return { nodeIds, edges };
}

/**
 * The graph node id(s) a claim resolves to — used to pulse them in the graph when hovered.
 */
export function claimNodeIds(claim: Claim): string[] {
  if (claim.mode === "A") {
    const ids = new Set<string>();
    claim.citations.forEach((c) => {
      const m = citationA(c).locator.match(/^(.*?)\s*--\s*.*?\s*-->\s*(.*)$/);
      if (m) {
        ids.add(m[1].trim());
        ids.add(m[2].trim());
      }
    });
    return [...ids];
  }
  if (claim.mode === "B") {
    const ids = new Set<string>();
    claim.citations.forEach((c) => citationB(c).nodes.forEach((n) => ids.add(n)));
    return [...ids];
  }
  return [];
}

export function edgeKey(source: string, target: string, relation?: string): string {
  return `${source}->${target}:${relation || "related"}`;
}

/**
 * Resolve an off-subgraph node being focused (e.g. clicked in EntityView): reports whether it
 * exists in `graph` and returns any committed edges linking it to nodes already on the canvas.
 */
export function edgesForFocusedNode(
  nodeId: string,
  graph: GraphJson | null,
  shownNodeIds: Set<string>,
  shownEdgeKeys: Set<string>,
): { exists: boolean; edges: SubEdge[] } {
  if (!graph || !graph.nodes.some((n) => n.id === nodeId)) {
    return { exists: false, edges: [] };
  }
  const withTarget = new Set(shownNodeIds);
  withTarget.add(nodeId);
  const edges: SubEdge[] = [];
  graph.links.forEach((l, i) => {
    if (l.source !== nodeId && l.target !== nodeId) return;
    if (!withTarget.has(l.source) || !withTarget.has(l.target)) return;
    const rel = l.relation || "related";
    const key = edgeKey(l.source, l.target, rel);
    if (shownEdgeKeys.has(key)) return;
    edges.push({
      id: `f${i}:${key}`,
      source: l.source,
      target: l.target,
      relation: rel,
      confidence: l.confidence || "EXTRACTED",
      source_file: l.source_file,
    });
  });
  return { exists: true, edges };
}

/** A node's real neighbours from the full graph that aren't already shown — click-to-expand. */
export function neighboursOf(
  nodeId: string,
  graph: GraphJson | null,
  shownNodeIds: Set<string>,
  shownEdgeKeys: Set<string>,
): { nodes: string[]; edges: SubEdge[] } {
  if (!graph) return { nodes: [], edges: [] };
  const newNodes = new Set<string>();
  const edges: SubEdge[] = [];
  graph.links.forEach((l, i) => {
    if (l.source !== nodeId && l.target !== nodeId) return;
    const key = edgeKey(l.source, l.target, l.relation);
    if (shownEdgeKeys.has(key)) return;
    const other = l.source === nodeId ? l.target : l.source;
    if (!shownNodeIds.has(other)) newNodes.add(other);
    edges.push({
      id: `x${i}:${key}`,
      source: l.source,
      target: l.target,
      relation: l.relation || "related",
      confidence: l.confidence || "EXTRACTED",
      source_file: l.source_file,
    });
  });
  return { nodes: [...newNodes], edges };
}
