import { test } from "node:test";
import assert from "node:assert/strict";
import { choices, matches, NO_FILTERS, stuck, type Queued } from "./review";

const now = Date.parse("2026-12-19T12:00:00Z");
const row = (owner: string, type: Queued["type"], at: string): Queued => ({
  owner, owner_name: owner.toUpperCase(), type, history: [{ at: "2026-01-01T00:00:00Z" }, { at }],
});
const ana = row("ana", "report", "2026-12-18T12:00:00Z"); // shared a day ago
const ben = row("ben", "dataset", "2026-10-01T12:00:00Z"); // over two months ago

test("filters by type, by who shared it and by when it reached the queue", () => {
  const pick = (f: Partial<typeof NO_FILTERS>) => [ana, ben].filter((r) => matches(r, { ...NO_FILTERS, ...f }, now));
  assert.deepEqual(pick({}), [ana, ben]);
  assert.deepEqual(pick({ type: "dataset" }), [ben]);
  assert.deepEqual(pick({ who: "ana" }), [ana]);
  assert.deepEqual(pick({ since: "week" }), [ana]);
  assert.deepEqual(pick({ since: "older" }), [ben]);
  assert.deepEqual(pick({ who: "ana", type: "dataset" }), []);
});

test("the choices are the values present, counted, by name", () => {
  assert.deepEqual(choices([ben, ana, ana], (r) => r.owner, (r) => r.owner_name), [
    { value: "ana", label: "ANA", n: 2 },
    { value: "ben", label: "BEN", n: 1 },
  ]);
  assert.deepEqual(choices([row("c", null, "2026-12-19T00:00:00Z")], (r) => r.type ?? "", (r) => r.type ?? ""), []);
});

test("an item read for over an hour is stuck; one started just now is not", () => {
  const old = row("a", null, "2026-12-19T10:30:00Z");
  const fresh = row("b", null, "2026-12-19T11:30:00Z");
  assert.deepEqual(stuck([old, fresh], now), [old]);
});
