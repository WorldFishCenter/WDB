import test from "node:test";
import assert from "node:assert/strict";

import { claimNodeIds, subgraphFromAssociations } from "./graphData";
import type { Claim } from "./contract";

test("subgraphFromAssociations keeps exactly the answer's nodes and edges", () => {
  const seed = subgraphFromAssociations([
    { source: "Peskas", target: "Kenya", relation: "operates in", confidence: "EXTRACTED" },
    { source: "FASA", target: "Kenya", relation: "operates in", confidence: "INFERRED" },
  ]);
  assert.deepEqual([...seed.nodeIds].sort(), ["FASA", "Kenya", "Peskas"]);
  assert.equal(seed.edges.length, 2);
  assert.equal(seed.edges[1].confidence, "INFERRED");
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
