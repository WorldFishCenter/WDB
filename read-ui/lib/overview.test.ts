import test from "node:test";
import assert from "node:assert/strict";

import { params, ranked, thin, timeline } from "./overview";

const c = (value: string, n: number, label = value) => ({ value, label, n });

test("the time axis has every week from the first day to the last, an empty one at 0", () => {
  const { per, rows } = timeline([c("2026-11-25", 2), c("2026-11-27", 1), c("2026-12-10", 4)]);
  assert.equal(per, "week");
  assert.deepEqual(rows.map((w) => [w.value, w.label, w.n]), [
    ["2026-11-23", "23–29 Nov 2026", 3], ["2026-11-30", "30 Nov 2026 – 6 Dec 2026", 0], ["2026-12-07", "7–13 Dec 2026", 4],
  ]);
  assert.deepEqual(timeline([]).rows, []);
});

test("past 26 weeks the time axis counts months, past two years years", () => {
  const months = timeline([c("2025-11-03", 2), c("2026-06-30", 1)]);
  assert.equal(months.per, "month");
  assert.deepEqual([months.rows.length, months.rows[0].label, months.rows[0].n, months.rows[7].label], [8, "Nov 2025", 2, "Jun 2026"]);
  assert.deepEqual(timeline([c("2020-01-02", 1), c("2020-05-01", 2), c("2022-12-31", 3)]).rows.map((y) => [y.label, y.n]),
    [["2020", 3], ["2021", 0], ["2022", 3]]);
});

test("bars rank largest first, then by name; thin lists keep what rests on two items or fewer", () => {
  const counts = [c("b", 1), c("a", 1), c("c", 5), c("d", 2)];
  assert.deepEqual(ranked(counts).map((x) => x.value), ["c", "d", "a", "b"]);
  assert.deepEqual(thin(counts).map((x) => x.value), ["a", "b", "d"]);
});

test("a Library link carries only the filters that are set", () => {
  assert.equal(params({ type: "", since: "any" }), "");
  assert.equal(params({ type: "report", since: "month", place: "t1" }), "?type=report&since=month&place=t1");
});
