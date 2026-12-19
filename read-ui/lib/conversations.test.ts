import test from "node:test";
import assert from "node:assert/strict";

import { downloadName, groups, type ConversationSummary } from "./conversations";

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
