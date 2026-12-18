import test from "node:test";
import assert from "node:assert/strict";

import { admit, AT_ONCE, MAX_BATCH, parseLinks, readable, sendAll, summary, type Status } from "./batch";

test("links are one per line, trimmed, blanks and repeats dropped", () => {
  assert.deepEqual(parseLinks(" https://a.org \n\nhttps://b.org\r\nhttps://a.org\n"), ["https://a.org", "https://b.org"]);
});

test("a batch leaves out repeats, unreadable files and what is over the limit, and says so", () => {
  const names = ["held.pdf", "a.pdf", "a.pdf", "b.exe", ...Array.from({ length: 5 }, (_, i) => `f${i}.csv`)];
  const r = admit(["held.pdf"], 4, names, (n) => n, readable);
  assert.deepEqual(r.add, ["a.pdf", "f0.csv", "f1.csv", "f2.csv"]);
  assert.deepEqual(r.over, ["f3.csv", "f4.csv"]);
  assert.equal(r.note, `Left out: 2 already in the list, 1 not a kind WDB reads, 2 over the limit of ${MAX_BATCH} at a time.`);
  assert.equal(admit([], 0, ["x"], (n) => n).add.length, 0);
  assert.equal(admit([], 3, ["x"], (n) => n).note, null);
});

test("each entry is sent on its own, never more than AT_ONCE at a time, and one failure stops nothing", async () => {
  let running = 0, most = 0;
  const seen: Record<number, Status["state"]> = {};
  const entries = Array.from({ length: 10 }, (_, i) => i);
  await sendAll(entries, async (i) => {
    running++;
    most = Math.max(most, running);
    await new Promise((r) => setTimeout(r, 5));
    running--;
    if (i === 1) throw new Error("The upload failed (503). Try again.");
    return { item: { id: `id${i}` }, new: i !== 2 };
  }, (i, s) => {
    seen[i] = s.state;
    if (s.state === "failed") assert.equal(s.error, "The upload failed (503). Try again.");
  });
  assert.equal(most, AT_ONCE);
  assert.equal(seen[1], "failed");
  assert.equal(seen[2], "duplicate");
  assert.equal(entries.filter((i) => seen[i] === "added").length, 8);
});

test("the summary says what is going on, then how it went", () => {
  assert.equal(summary([{ state: "waiting" }]), "");
  assert.equal(summary([{ state: "adding" }, { state: "added", id: "a" }, { state: "waiting" }]), "Adding: 1 of 2 done.");
  assert.equal(summary([{ state: "added", id: "a" }, { state: "duplicate", id: "b" }, { state: "failed", error: "x" }]),
    "All 3 done: 1 added, 1 already in WDB, 1 failed.");
});
