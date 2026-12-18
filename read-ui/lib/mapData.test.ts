import test from "node:test";
import assert from "node:assert/strict";

import { analyse, neighbourhood, search, type Category, type MapData } from "./mapData";

function thing(id: string, category: Category, items: string[], aliases: string[] = []) {
  return { id, category, name: id, aliases, codes: [], description: "", visibility: "org" as const, items };
}

function link(subject: string, object: string, item = "i1") {
  return { id: `${subject}-${object}`, subject, relation: "r", object, quote: "q", basis: "extracted" as const,
           note: "", author_name: "", at: "", item };
}

// Two triangles joined by one link (c — d), and a thing with no link.
const DATA: MapData = {
  things: [
    thing("a", "project", ["i1", "i2"]), thing("b", "place", ["i1"]), thing("c", "topic", ["i1"]),
    thing("d", "topic", ["i3"]), thing("e", "species", ["i3"]), thing("f", "dataset", ["i3"]),
    thing("Lone", "person", ["i2"], ["Solo"]),
  ],
  links: [link("a", "b"), link("b", "c"), link("a", "c"), link("c", "d"),
          link("d", "e", "i3"), link("e", "f", "i3"), link("d", "f", "i3"), link("a", "a")],
  items: {},
};

test("analyse finds the two clusters, names each by its main topic, and the bridge between them", () => {
  const m = analyse(DATA);
  assert.deepEqual(m.clusters.map((c) => c.things), [["a", "b", "c"], ["d", "e", "f"]]);
  assert.deepEqual(m.clusters.map((c) => c.name), ["c", "d"]);
  assert.deepEqual(m.bridges, [{ thing: "c", clusters: [1] }, { thing: "d", clusters: [0] }]);
  assert.deepEqual(m.isolated, ["Lone"]);
  // Thin: a cluster resting on THIN items or fewer.
  assert.deepEqual(m.clusters.map((c) => [c.items, c.thin]), [[["i1", "i2"], true], [["i3"], true]]);
  // A self-link is no neighbour.
  assert.deepEqual([...m.neighbours.get("a")!].sort(), ["b", "c"]);
});

test("the same data gives the same clusters every time", () => {
  assert.deepEqual(analyse(DATA).clusters, analyse(DATA).clusters);
});

test("neighbourhood reaches one or two links out", () => {
  const m = analyse(DATA);
  assert.deepEqual([...neighbourhood(m, "a", 1)].sort(), ["a", "b", "c"]);
  assert.deepEqual([...neighbourhood(m, "a", 2)].sort(), ["a", "b", "c", "d"]);
});

test("search matches names and other names, ignoring case and accents", () => {
  const m = analyse({ ...DATA, things: [...DATA.things, thing("Moçambique", "place", [])] });
  assert.deepEqual(search(m, "mocam").map((t) => t.id), ["Moçambique"]);
  assert.deepEqual(search(m, "solo").map((t) => t.id), ["Lone"]);
  assert.deepEqual(search(m, "  "), []);
});
