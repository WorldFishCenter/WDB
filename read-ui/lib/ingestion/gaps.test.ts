import test from "node:test";
import assert from "node:assert/strict";

import { countGaps, fromEditable, isPlaceholder, plainDomain, toEditable } from "./gaps";
import type { DraftedNote } from "./types";

// The shape wdb_ingest/drafting.py drafts for a tidy CSV.
const DRAFT: DraftedNote = {
  template: "A",
  filename: "kenya_yield_2025_dict.md",
  title: "Data dictionary: kenya_yield_2025.csv",
  summary: "kenya_yield_2025.csv — part of the peskas initiative. 6 rows × 4 columns. (Auto-drafted; value domains are real, review meanings + grain before approving.)",
  grain: "One row = … (state what one row IS in domain terms).",
  columns: [
    { name: "plot_id", meaning: "(describe what this column means — review)", domain: "6 distinct" },
    { name: "yield_kg", meaning: "Harvested weight per plot, in kg", domain: "range 29.4–51.7" },
  ],
  relatedFiles: ["peskas_about.md (the initiative this dataset belongs to)"],
};

test("isPlaceholder recognises the drafter's placeholders only", () => {
  assert.equal(isPlaceholder("(describe what this column means — review)"), true);
  assert.equal(isPlaceholder("One row = … (state what one row IS)"), true);
  assert.equal(isPlaceholder("One row = one harvest from one plot"), false);
  assert.equal(isPlaceholder("Harvested weight, in kg"), false);
});

test("countGaps counts the summary remark, the grain and each undescribed column", () => {
  assert.equal(countGaps(DRAFT), 3);
});

test("toEditable blanks placeholders and fromEditable restores the ones left empty", () => {
  const edited = toEditable(DRAFT);
  assert.equal(edited.summary, "kenya_yield_2025.csv — part of the peskas initiative. 6 rows × 4 columns.");
  assert.equal(fromEditable(edited, DRAFT).summary, DRAFT.summary); // untouched: the remark comes back
  assert.equal(fromEditable(edited, DRAFT, true).summary, edited.summary); // confirmed: it reads right
  assert.equal(edited.grain, "");
  assert.equal(edited.columns![0].meaning, "");
  edited.grain = "One harvest from one plot on one date";
  const back = fromEditable(edited, DRAFT);
  assert.equal(back.grain, "One harvest from one plot on one date");
  assert.equal(back.columns![0].meaning, DRAFT.columns![0].meaning); // still a gap, still honest
  assert.equal(countGaps(back), 2);
});

test("a document note's key concepts count as one gap until written", () => {
  const doc: DraftedNote = {
    template: "B",
    filename: "brief_context.md",
    title: "Context: brief.md",
    summary: "A brief on pond aquaculture in Bangladesh.",
    keyConcepts: ["(topics, regions, methods, or entities this file is about — review)"],
    relatedFiles: [],
  };
  assert.equal(countGaps(doc), 1);
  const edited = toEditable(doc);
  assert.deepEqual(edited.keyConcepts, []);
  assert.deepEqual(fromEditable(edited, doc).keyConcepts, doc.keyConcepts);
  edited.keyConcepts = ["Pond aquaculture", " Bangladesh ", ""];
  assert.deepEqual(fromEditable(edited, doc).keyConcepts, ["Pond aquaculture", "Bangladesh"]);
});

test("plainDomain reads value domains in plain words", () => {
  assert.equal(plainDomain("6 distinct ∈ {P001, P002}"), "6 values: P001, P002");
  assert.equal(plainDomain("range 29.4–51.7"), "from 29.4 to 51.7");
  assert.equal(plainDomain("2025-02-14 → 2025-05-03"), "from 2025-02-14 to 2025-05-03");
  assert.equal(plainDomain("identifier — 40 distinct (e.g. T1, T2)"), "40 different values, for example T1, T2");
});
