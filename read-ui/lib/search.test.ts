import test from "node:test";
import assert from "node:assert/strict";

import { hits, query, step, type Found } from "./search";
import type { Row } from "./items";

test("a list's query string leaves out the server's defaults", () => {
  assert.equal(query({}), "limit=25");
  assert.equal(query({ q: " peskas ", sort: "newest", offset: 0, type: "", since: "any" }), "limit=25&q=peskas");
  assert.equal(query({ sort: "connected", offset: 50, place: "mz" }), "limit=25&sort=connected&offset=50&place=mz");
});

test("search results open the item, the thing on the Map, or the conversation", () => {
  const found: Found = {
    items: [{ id: "i1", title: "Peskas report", type: "report" } as Row],
    total_items: 3,
    things: [{ id: "t 1", name: "Mozambique", category: "place", aliases: [], codes: [], description: "", visibility: "org" }],
    conversations: [{ id: "c1", title: "", created: "" }],
  };
  assert.deepEqual(hits(found, " pes ", (r) => r.title).map((h) => [h.group, h.label, h.href]), [
    ["Items", "Peskas report", "/items/i1"],
    ["Items", "See all 3 items in the Library", "/library?q=pes"],
    ["Things", "Mozambique", "/map?thing=t%201"],
    ["Conversations", "Untitled conversation", "/c/c1"],
  ]);
  assert.equal(hits({ ...found, total_items: 1 }, "pes", (r) => r.title).length, 3);
});

test("the arrow keys go round the results", () => {
  assert.equal(step(0, 1, 3), 1);
  assert.equal(step(2, 1, 3), 0);
  assert.equal(step(0, -1, 3), 2);
  assert.equal(step(0, 1, 0), -1);
});
