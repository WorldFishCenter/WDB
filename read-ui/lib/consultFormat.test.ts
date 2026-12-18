import test from "node:test";
import assert from "node:assert/strict";

import { copyText, markerRuns, numberCitations, paragraphs } from "./consultFormat";
import type { CitationA, CitationB, ReplyPart } from "./contract";

const quote: CitationB = { type: "B", source_file: "peskas.pdf", note: "", location: "page 2", quote: "Peskas records catch.",
  nodes: [], item: "d1", title: "Peskas overview" };
const link: CitationA = { type: "A", source_file: "peskas.pdf", note: "runs", subject: "WorldFish", relation: "runs", object: "Peskas",
  confidence: "EXTRACTED", item: "d1", title: "Peskas overview" };
const parts: ReplyPart[] = [
  { type: "claim", mode: "B", text: "Peskas records catch at landing sites. ", citations: [quote] },
  { type: "advice", text: "You could build on it.\n\nNext, " },
  { type: "claim", mode: "AB", text: "WorldFish runs Peskas, which records catch.", citations: [link, quote] },
];

test("a citation used twice keeps its first number", () => {
  const { refs, nums } = numberCitations(parts);
  assert.equal(refs.length, 2);
  assert.deepEqual(nums, [[1], [], [2, 1]]);
});

test("paragraphs split at blank lines and the numbers sit on the end of each claim", () => {
  const { nums } = numberCitations(parts);
  const paras = paragraphs(parts, nums);
  assert.equal(paras.length, 2);
  assert.deepEqual(paras[0].map((s) => [s.advice, s.nums]), [[false, [1]], [true, []]]);
  assert.deepEqual(paras[1].map((s) => [s.text, s.advice, s.nums]),
    [["Next, ", true, []], ["WorldFish runs Peskas, which records catch.", false, [2, 1]]]);
});

test("the copy carries every reference, numbered as shown", () => {
  assert.equal(
    copyText(parts),
    "Peskas records catch at landing sites. [1] You could build on it.\n\n" +
      "Next, WorldFish runs Peskas, which records catch. [2, 1]\n\n" +
      "References\n" +
      "[1] Peskas overview, page 2. “Peskas records catch.”\n" +
      "[2] Peskas overview. Link: WorldFish runs Peskas (“runs”)",
  );
});

test("a reply of advice only copies without references", () => {
  assert.equal(copyText([{ type: "advice", text: "Which project do you mean?" }]), "Which project do you mean?");
});

test("a run of three or more consecutive sources is one marker", () => {
  assert.deepEqual(markerRuns([1]), [[1, 1]]);
  assert.deepEqual(markerRuns([2, 1]), [[2, 2], [1, 1]]);
  assert.deepEqual(markerRuns([3, 4]), [[3, 3], [4, 4]]);
  assert.deepEqual(markerRuns([3, 4, 5, 6, 9, 1]), [[3, 6], [9, 9], [1, 1]]);
});
