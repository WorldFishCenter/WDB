import test from "node:test";
import assert from "node:assert/strict";

import {
  buildNodeMeta,
  claimNodeIds,
  communityColor,
  communityName,
  computeDegrees,
  edgesForFocusedNode,
  neighboursOf,
  prettifyId,
  subgraphFromAssociations,
  type GraphJson,
} from "./graphData";
import type { Claim } from "./contract";

const SAMPLE_GRAPH: GraphJson = {
  nodes: [
    { id: "peskas_hub", label: "Peskas", community: 0, file_type: "hub", source_file: "peskas/peskas_about.md" },
    { id: "shared_kenya", label: "Kenya", community: 9 },
    { id: "fasa_repo", community: 4 },
  ],
  links: [
    { source: "peskas_hub", target: "shared_kenya", relation: "operates_in", confidence: "EXTRACTED" },
    { source: "fasa_repo", target: "shared_kenya", relation: "operates_in", confidence: "INFERRED" },
  ],
};

test("prettifyId strips initiative prefixes and capitalizes", () => {
  assert.equal(prettifyId("peskas_validation_engine"), "Validation engine");
  assert.equal(prettifyId("fasa_repo"), "Repo");
  assert.equal(prettifyId("shared_kenya"), "Kenya");
});

test("community metadata returns canonical names and wraps colors safely", () => {
  assert.equal(communityName(0), "Peskas Platform & Scaling");
  assert.equal(communityName(99), "Community 99");
  assert.equal(communityColor(0), "#508fda");
  assert.ok(communityColor(42).startsWith("#"));
});

test("buildNodeMeta and computeDegrees derive lookup tables from graph.json", () => {
  const meta = buildNodeMeta(SAMPLE_GRAPH);
  assert.equal(meta.get("peskas_hub")?.label, "Peskas");
  assert.equal(meta.get("fasa_repo")?.label, "Repo");
  assert.equal(meta.get("fasa_repo")?.community, 4);

  const deg = computeDegrees(SAMPLE_GRAPH);
  assert.equal(deg.get("shared_kenya"), 2);
  assert.equal(deg.get("peskas_hub"), 1);
  assert.equal(deg.get("fasa_repo"), 1);
});

test("subgraphFromAssociations and neighboursOf expand only unseen edges", () => {
  const seed = subgraphFromAssociations([
    { source: "peskas_hub", target: "shared_kenya", relation: "operates_in", confidence: "EXTRACTED" },
  ]);
  assert.deepEqual([...seed.nodeIds].sort(), ["peskas_hub", "shared_kenya"]);
  assert.equal(seed.edges.length, 1);

  const shownEdges = new Set(["peskas_hub->shared_kenya:operates_in"]);
  const next = neighboursOf("shared_kenya", SAMPLE_GRAPH, seed.nodeIds, shownEdges);
  assert.deepEqual(next.nodes, ["fasa_repo"]);
  assert.equal(next.edges.length, 1);
  assert.equal(next.edges[0].confidence, "INFERRED");
});

test("claimNodeIds extracts endpoints for Mode A and joined nodes for Mode B", () => {
  const claimA: Claim = {
    text: "Peskas operates in Kenya.",
    mode: "A",
    citations: [
      {
        source_file: "peskas/peskas_about.md",
        note: "Scope",
        locator: "peskas_hub --operates_in--> shared_kenya",
        confidence: "EXTRACTED",
      },
    ],
  };
  assert.deepEqual(claimNodeIds(claimA).sort(), ["peskas_hub", "shared_kenya"]);

  const claimB: Claim = {
    text: "Validation checks catch.",
    mode: "B",
    citations: [
      {
        source_file: "peskas/doc.pdf",
        note: "peskas/doc_context.md",
        location: "page 1",
        quote: "Validation",
        nodes: ["peskas_validation_engine"],
      },
    ],
  };
  assert.deepEqual(claimNodeIds(claimB), ["peskas_validation_engine"]);
});

test("edgesForFocusedNode resolves off-subgraph node and edges into shown canvas", () => {
  const shown = new Set(["peskas_hub", "shared_kenya"]);
  const shownEdges = new Set(["peskas_hub->shared_kenya:operates_in"]);
  const found = edgesForFocusedNode("fasa_repo", SAMPLE_GRAPH, shown, shownEdges);
  assert.equal(found.exists, true);
  assert.equal(found.edges.length, 1);
  assert.equal(found.edges[0].source, "fasa_repo");
  assert.equal(found.edges[0].target, "shared_kenya");

  const missing = edgesForFocusedNode("nonexistent", SAMPLE_GRAPH, shown, shownEdges);
  assert.equal(missing.exists, false);
  assert.equal(missing.edges.length, 0);
});
