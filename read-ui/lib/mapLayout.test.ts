import test from "node:test";
import assert from "node:assert/strict";

import { analyse, type Category, type MapData } from "./mapData";
import { buildMapGraph, computeEgoLayout, findShortestPath, shortLabel } from "./mapLayout";

function thing(id: string, category: Category, items: string[], name = id) {
  return { id, category, name, aliases: [], codes: [], description: "", visibility: "org" as const, items };
}

function link(subject: string, object: string, relation = "uses", basis: "extracted" | "inferred" = "extracted", item = "i1") {
  return { id: `${subject}-${object}-${relation}`, subject, relation, object, quote: "q", basis,
           note: "", author_name: "", at: "", item };
}

// Two major clusters (3 nodes each) joined by a bridge (c — d), one small 2-node cluster (g — h), and one isolated node.
const DATA: MapData = {
  things: [
    thing("a", "project", ["i1", "i2"]),
    thing("b", "place", ["i1"]),
    thing("c", "topic", ["i1"]),
    thing("d", "topic", ["i3"]),
    thing("e", "species", ["i3"]),
    thing("f", "dataset", ["i3"]),
    thing("g", "organisation", ["i4"]),
    thing("h", "person", ["i4"]),
    thing("lone", "person", ["i2"], "Unlinked Person"),
  ],
  links: [
    link("a", "b", "operates in"),
    link("b", "c", "relates to"),
    link("a", "c", "studies"),
    link("c", "d", "bridges", "inferred"),
    link("d", "e", "covers", "extracted", "i3"),
    link("e", "f", "recorded in", "extracted", "i3"),
    link("d", "f", "uses", "extracted", "i3"),
    link("g", "h", "employs", "extracted", "i4"),
  ],
  items: {},
};

test("buildMapGraph lays out distinctive non-overlapping cluster regions deterministically", () => {
  const m1 = analyse(DATA);
  const g1 = buildMapGraph(m1, DATA);
  const m2 = analyse({ ...DATA, things: [...DATA.things], links: [...DATA.links] });
  const g2 = buildMapGraph(m2, DATA);

  // Deterministic positions across runs.
  assert.deepEqual(g1.basePositions, g2.basePositions);

  // Two major regions plus one grouped "small" region.
  assert.equal(g1.regions.length, 3);
  assert.equal(g1.regions.some((r) => r.id === "small"), true);

  // No two region bounding boxes overlap.
  for (let i = 0; i < g1.regions.length; i++) {
    for (let j = i + 1; j < g1.regions.length; j++) {
      const a = g1.regions[i].bounds;
      const b = g1.regions[j].bounds;
      const overlaps = a.minX < b.maxX && a.maxX > b.minX && a.minY < b.maxY && a.maxY > b.minY;
      assert.equal(overlaps, false, `regions ${g1.regions[i].name} and ${g1.regions[j].name} overlapped`);
    }
  }

  // Cross-cluster bridge is tagged inferred + crossCluster; isolated node sits below the connected regions.
  const bridge = g1.pairs.get("c|d");
  assert.ok(bridge);
  assert.equal(bridge.inferred, true);
  assert.equal(bridge.crossCluster, true);

  const lowestRegionY = Math.min(...g1.regions.map((r) => r.bounds.minY));
  assert.ok(g1.basePositions.lone.y < lowestRegionY);
});

test("computeEgoLayout puts the center at (0,0), direct neighbours on ring 1, and 2-step neighbours on ring 2", () => {
  const model = analyse(DATA);
  const ego1 = computeEgoLayout(model, "a", 1);
  assert.deepEqual(ego1.positions.a, { x: 0, y: 0 });
  assert.deepEqual([...ego1.ring1].sort(), ["b", "c"]);
  assert.equal(ego1.ring2.size, 0);

  const ego2 = computeEgoLayout(model, "a", 2);
  assert.deepEqual([...ego2.ring2], ["d"]);
  const d1 = Math.hypot(ego2.positions.b.x, ego2.positions.b.y);
  const d2 = Math.hypot(ego2.positions.d.x, ego2.positions.d.y);
  assert.ok(Math.abs(d1 - ego2.ring1Radius) < 1e-6);
  assert.ok(Math.abs(d2 - ego2.ring2Radius) < 1e-6);
  assert.ok(d2 > d1);
});

test("findShortestPath finds shortest multi-hop paths and returns null for disconnected pairs", () => {
  const model = analyse(DATA);
  const built = buildMapGraph(model, DATA);

  const found = findShortestPath(built, "a", "f");
  assert.ok(found);
  assert.deepEqual(found.nodeIds, ["a", "c", "d", "f"]);
  assert.equal(found.steps.length, 3);
  assert.equal(found.steps[1].pair.inferred, true);

  assert.equal(findShortestPath(built, "a", "g"), null);
  assert.equal(findShortestPath(built, "a", "lone"), null);
  assert.equal(findShortestPath(built, "a", "a"), null);

  // Respects hidden category filters (hiding "topic" removes c and d, breaking the bridge).
  assert.equal(findShortestPath(built, "a", "f", new Set<Category>(["topic"])), null);
});

test("shortLabel truncates long names cleanly", () => {
  assert.equal(shortLabel("Peskas Kenya"), "Peskas Kenya");
  const long = "Technical Guidelines for Small-Scale Fisheries Data Harmonization";
  const cut = shortLabel(long, 30);
  assert.ok(cut.length <= 30 && cut.endsWith("…"));
});
