import { test } from "node:test";
import assert from "node:assert/strict";
import { approveBatch, choices, matches, NO_FILTERS, stuck, type Queued } from "./review";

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

test("approveBatch runs sequentially and keeps failed items selected while reporting approved items", async () => {
  const rows = [
    { id: "i1", title: "Catch survey" },
    { id: "i2", title: "Draft policy" },
    { id: "i3", title: "Species guide" },
  ];
  let inFlight = 0;
  let maxInFlight = 0;
  const order: string[] = [];
  const res = await approveBatch(rows, (r) => r.title, async (id) => {
    inFlight++;
    maxInFlight = Math.max(maxInFlight, inFlight);
    order.push(id);
    await new Promise((r) => setTimeout(r, 5));
    inFlight--;
    if (id === "i2") throw new Error("Already moved");
  });
  assert.equal(maxInFlight, 1);
  assert.deepEqual(order, ["i1", "i2", "i3"]);
  assert.equal(res.approvedCount, 2);
  assert.deepEqual(res.failed, [{ id: "i2", name: "Draft policy", error: "Already moved" }]);
  assert.deepEqual([...res.remainingIds], ["i2"]);
  assert.match(res.outcome, /^2 items approved:/);

  const single = await approveBatch([rows[0]], (r) => r.title, async () => {});
  assert.match(single.outcome, /^1 item approved:.*see it\.$/);
});
