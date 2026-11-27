import test from "node:test";
import assert from "node:assert/strict";

import {
  citedNumbers,
  cleanQuote,
  groupDigits,
  headlineNumber,
  marginEntries,
  stackNotes,
  linkCitations,
  parseCiteHref,
  parseFact,
  splitComputed,
  splitNumbers,
} from "./answerFormat";
import type { Claim } from "./contract";

const factClaim = (text: string, confidence: "EXTRACTED" | "INFERRED"): Claim => ({
  mode: "A",
  text,
  citations: [{ source_file: "peskas/peskas_about.md", note: "", locator: "a --part_of--> b", confidence }],
});

test("parseFact splits a stated graph fact and humanises the relation", () => {
  const f = parseFact(factClaim("Beach Management Units (BMUs) —shares_data_with→ Peskas", "EXTRACTED"));
  assert.deepEqual(f, {
    subject: "Beach Management Units (BMUs)",
    relation: "shares data with",
    object: "Peskas",
    inferred: false,
    parsed: true,
  });
});

test("parseFact drops the INFERRED suffix and flags it from the citation", () => {
  const f = parseFact(factClaim("COASTS (regional) —part_of→ Peskas  [INFERRED — discount]", "INFERRED"));
  assert.equal(f.object, "Peskas");
  assert.equal(f.inferred, true);
});

test("parseFact falls back to the raw text when the shape is unknown", () => {
  const f = parseFact(factClaim("Peskas operates in Kenya", "EXTRACTED"));
  assert.equal(f.parsed, false);
  assert.equal(f.subject, "Peskas operates in Kenya");
});

test("splitComputed separates statement, assumptions and confidence", () => {
  const c = splitComputed(
    "Average tot catch kg per trip for gaul_1_name=Kwale is 31.88 (computed over 50422 trips). Assumption(s): Collapse to distinct trip_id first; Filter to Kwale county via gaul_1_name. (confidence 0.90)",
  );
  assert.equal(c.statement, "Average tot catch kg per trip for gaul_1_name=Kwale is 31.88 (computed over 50422 trips).");
  assert.deepEqual(c.assumptions, ["Collapse to distinct trip_id first", "Filter to Kwale county via gaul_1_name"]);
  assert.equal(c.confidence, "0.90");
});

test("splitComputed leaves a plain statement untouched", () => {
  const text = "Average total catch kg per trip by gaul_1_name (top: Lamu = 71.98; 5 groups).";
  assert.deepEqual(splitComputed(text), { statement: text, assumptions: [], confidence: null });
});

test("splitNumbers marks standalone numbers but not digits inside identifiers", () => {
  const nums = splitNumbers("gaul_1_name=Kwale is 31.88 over 50,422 trips").filter((p) => p.num);
  assert.deepEqual(nums.map((p) => p.text), ["31.88", "50,422"]);
});

test("linkCitations links only real passage numbers and keeps existing links", () => {
  const md = "Surveys [3] and trackers [4][6] [3]; see [9] and [docs](https://x.org) [2](https://y.org).";
  assert.equal(
    linkCitations(md, 6),
    "Surveys [3](#cite-3-0) and trackers [4](#cite-4-0)[6](#cite-6-0) [3](#cite-3-1); see [9] and [docs](https://x.org) [2](https://y.org).",
  );
  assert.deepEqual(citedNumbers(md, 6), [3, 4, 6]);
  assert.equal(parseCiteHref("https://x.org"), null);
});

test("linkCitations flags a passage's first marker in each later section", () => {
  const md = "## A\nOne [5] two [5]\n\n---\n\n## B\nThree [5] four [5]";
  assert.equal(
    linkCitations(md, 5),
    "## A\nOne [5](#cite-5-0) two [5](#cite-5-1)\n\n---\n\n## B\nThree [5](#cite-5-2-s) four [5](#cite-5-3)",
  );
  assert.deepEqual(parseCiteHref("#cite-5-2-s"), { n: 5, occurrence: 2, sectionFirst: true });
  assert.deepEqual(parseCiteHref("#cite-5-3"), { n: 5, occurrence: 3, sectionFirst: false });
});

test("groupDigits groups long whole numbers only", () => {
  assert.deepEqual(["50422", "2018", "31.88"].map(groupDigits), ["50,422", "2018", "31.88"]);
});

test("headlineNumber takes the reported value, not counts or digits in names", () => {
  assert.equal(headlineNumber("Average tot catch kg per trip for gaul_1_name=Kwale is 31.88 (computed over 50422 trips)."), "31.88");
  assert.equal(headlineNumber("Average total catch kg per trip by gaul_1_name (top: Lamu = 71.98; 5 groups)."), null);
});

test("stackNotes keeps notes beside their markers, clears overlaps, and ends with the prose", () => {
  // two notes far apart stay at their markers
  assert.deepEqual(stackNotes([0, 500], [100, 100], 1000).tops, [0, 500]);
  // a collision pushes the second note below the first
  assert.deepEqual(stackNotes([0, 50], [100, 100], 1000).tops, [0, 116]);
  // notes that would run past the prose are pulled up to end at it
  const { tops, end } = stackNotes([800, 850], [100, 100], 1000);
  assert.deepEqual(tops, [784, 900]);
  assert.equal(end, 1000);
  // a stack taller than the prose grows past it rather than overlapping
  assert.equal(stackNotes([0, 0], [600, 600], 1000).end, 1216);
});

test("marginEntries lists first markers and section-first repeats only", () => {
  const linked = "a [5](#cite-5-0) b [5](#cite-5-1) c [4](#cite-4-0) d [5](#cite-5-2-s)";
  assert.deepEqual(marginEntries(linked), [
    { n: 5, occurrence: 0, compact: false },
    { n: 4, occurrence: 0, compact: false },
    { n: 5, occurrence: 2, compact: true },
  ]);
});

test("cleanQuote drops heading marks and collapses whitespace", () => {
  assert.equal(cleanQuote("## Summary\nValidated   trip\nrecords"), "Summary Validated trip records");
});
