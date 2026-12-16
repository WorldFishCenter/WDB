/**
 * The answer's graph: its `associations` as nodes and edges, and the nodes a claim names.
 * Zero React or browser dependencies, so it is testable in Node.
 */

import type { Association, Claim, Confidence } from "./contract";
import { citationA, citationB } from "./contract";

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
