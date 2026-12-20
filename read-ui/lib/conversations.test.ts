import test from "node:test";
import assert from "node:assert/strict";

import { conversationCost, costDetail, downloadName, formatCost, groups, type ConversationSummary } from "./conversations";

const NOW = new Date("2026-12-19T15:00:00").getTime();
const row = (id: string, created: string, pinned = false): ConversationSummary =>
  ({ id, title: id, created, turns: 1, draft: false, pinned });

test("pinned conversations come first, then the days people scan a history by", () => {
  const list = [row("p", "2026-01-02T10:00:00", true), row("today", "2026-12-19T09:00:00"),
    row("week", "2026-12-15T09:00:00"), row("old", "2026-11-01T09:00:00"), row("p2", "2026-12-19T08:00:00", true)];
  assert.deepEqual(groups(list, NOW).map(([name, rows]) => [name, rows.map((r) => r.id)]),
    [["Pinned", ["p", "p2"]], ["Today", ["today"]], ["Previous 7 days", ["week"]], ["Older", ["old"]]]);
});

test("a download is named by the heading's first words, safe on every system", () => {
  assert.equal(downloadName("What has Peskas done in Moçambique? (2020–2024)", "docx"),
    "What has Peskas done in Moçambique 2020 2024.docx");
  assert.equal(downloadName("A/B: one, two, three, four, five, six, seven, eight", "markdown"), "A B one two three four five six.md");
  assert.equal(downloadName("???", "markdown"), "WDB answer.md");
});

test("conversationCost sums per-turn costs and formats compactly with token details", () => {
  assert.equal(conversationCost([{ cost: null }, {}]), null);
  const total = conversationCost([
    { cost: { usd: 0.0125, in_tok: 1000, out_tok: 200, cache_write: 500, cache_read: 0, calls: 2 } },
    { cost: null },
    { cost: { usd: 0.0375, in_tok: 2000, out_tok: 300, cache_write: 0, cache_read: 1500, calls: 3 } },
  ]);
  assert.deepEqual(total, { usd: 0.05, in_tok: 3000, out_tok: 500, cache_write: 500, cache_read: 1500, calls: 5 });
  assert.equal(formatCost(0), "$0.00");
  assert.equal(formatCost(0.00042), "$0.0004");
  assert.equal(formatCost(0.0042), "$0.004");
  assert.equal(formatCost(0.05), "$0.05");
  assert.equal(costDetail(total!), "$0.0500 · 5 calls · 5,000 in / 500 out tokens");
});
