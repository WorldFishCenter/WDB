import test from "node:test";
import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";

import {
  asOf,
  chartPoints,
  chartWords,
  niceTicks,
  citedNumbers,
  cleanQuote,
  columnWords,
  formatCell,
  groupDigits,
  headlineNumber,
  marginEntries,
  matchedNames,
  stackNotes,
  linkCitations,
  parseCiteHref,
  factOf,
  splitNumbers,
  writtenAnswer,
} from "./answerFormat";
import { isCitationA, isCitationB, isCitationC, type CitationB, type Claim, type RouterAnswer } from "./contract";

const factClaim = (text: string, confidence: "EXTRACTED" | "INFERRED"): Claim => ({
  mode: "A",
  text,
  citations: [{ type: "A", source_file: "peskas/peskas_about.md", note: "",
    subject: "Beach Management Units (BMUs)", relation: "shares_data_with", object: "Peskas", confidence }],
});

test("factOf shows a listed link from its citation and humanises the relation", () => {
  const f = factOf(factClaim("Beach Management Units (BMUs) shares_data_with Peskas", "INFERRED"));
  assert.deepEqual(f, {
    subject: "Beach Management Units (BMUs)",
    relation: "shares data with",
    object: "Peskas",
    inferred: true,
    parsed: true,
  });
});

test("factOf keeps a reasoned answer's own words", () => {
  const f = factOf(factClaim("Yes: the BMUs share their data with Peskas.", "EXTRACTED"));
  assert.equal(f.parsed, false);
  assert.equal(f.subject, "Yes: the BMUs share their data with Peskas.");
});

// The fixtures are the API's wire form exactly (wdb_contract/tests/test_wire.py checks them).
const fixtures: [string, RouterAnswer][] = readdirSync("fixtures").map((f) => [
  f,
  JSON.parse(readFileSync(`fixtures/${f}`, "utf8")) as RouterAnswer,
]);

test("every fixture citation is one of the three types", () => {
  for (const [f, a] of fixtures)
    for (const c of a.claims.flatMap((cl) => cl.citations))
      assert.equal([isCitationA(c), isCitationB(c), isCitationC(c)].filter(Boolean).length, 1, f);
});

test("a fixture's listed connection reads as a link, and two assumptions stay two", () => {
  const items = fixtures.find(([f]) => f === "items_blend.json")![1];
  assert.deepEqual(factOf(items.claims.find((c) => c.mode === "A")!), {
    subject: "Peskas", relation: "operates in", object: "Mozambique", inferred: false, parsed: true,
  });
  const computed = fixtures.find(([f]) => f === "markdown_blend.json")![1].claims.find((c) => c.mode === "C")!;
  const cite = computed.citations.find(isCitationC)!;
  assert.equal(cite.assumptions.length, 2);
  assert.ok(!computed.text.includes("Assumption"));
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

test("cleanQuote drops Markdown emphasis marks but keeps the words", () => {
  assert.equal(cleanQuote("Runs in **Malaysia, Kenya** and __Timor__; 2 * 3"), "Runs in Malaysia, Kenya and Timor; 2 * 3");
});

test("cleanQuote keeps a Markdown link's or code's words and drops the marks", () => {
  assert.equal(cleanQuote("Led by [WorldFish](https://worldfishcenter.org) and ![a map](map.png) [ ] for `KEFS`"),
    "Led by WorldFish and a map [ ] for KEFS");
});

const passage = (quote: string): CitationB => ({ type: "B", source_file: "peskas.pdf", note: "", location: "page 2", quote,
  nodes: [], item: "d1", title: "Peskas overview" });
const stretch = (text: string, ...quotes: string[]): Claim => ({ mode: "B", text, citations: quotes.map(passage) });

test("Mode B's claims are one text, its passages numbered once, markers where each claim ends", () => {
  const { markdown, passages } = writtenAnswer([
    stretch("## Peskas\n\nPeskas records catch at landing sites. ", "records catch"),
    stretch("It validates each survey.\n\n", "validates", "records catch"),
    stretch("Kenya uses it too.", "Kenya"),
  ]);
  assert.equal(markdown,
    "## Peskas\n\nPeskas records catch at landing sites.[1] It validates each survey.[2][1]\n\nKenya uses it too.[3]");
  assert.deepEqual(passages.map((p) => p.quote), ["records catch", "validates", "Kenya"]);
});

test("an answer kept with trimmed stretches reads as one text, and a stretch's leading full stop closes the one before", () => {
  const { markdown } = writtenAnswer([
    stretch("Peskas records catch", "records catch"),
    stretch(". It validates each survey", "validates"),
    stretch("[1] Kenya uses it [2].", "uses", "Kenya"),
  ]);
  assert.equal(markdown, "Peskas records catch.[1] It validates each survey[2] [3] Kenya uses it [4].");
});

test("a trimmed stretch that opens a list item or a heading starts its own line", () => {
  const { markdown } = writtenAnswer([
    stretch("Peskas records catch.", "a"),
    stretch("- It validates surveys.", "b"),
    stretch("## Kenya\n\nKenya uses it.", "c"),
  ]);
  assert.equal(markdown, "Peskas records catch.[1]\n- It validates surveys.[2]\n\n## Kenya\n\nKenya uses it.[3]");
});

test("a bar chart draws the largest first and only its top bars; a line runs in time order", () => {
  const bar = fixtures.find(([f]) => f === "quantitative_c.json")![1].figures[0];
  const top = chartPoints({ ...bar, spec: { ...bar.spec, top: 2 } });
  assert.deepEqual(top.points.map((p) => p.value), [71.98, 60.92]);
  assert.equal(top.rest, bar.result.length - 2);
  assert.match(chartWords("bar", top.points), /^Lamu is highest at 71\.98, Tana River lowest at 60\.92\.$/);

  const line = fixtures.find(([f]) => f === "trend_c.json")![1].figures[0];
  const shuffled = chartPoints({ ...line, result: [...line.result].reverse() });
  assert.equal(shuffled.kind, "line");
  assert.deepEqual(shuffled.points.map((p) => p.label), ["2019", "2020", "2021", "2022", "2023", "2024"]);
  assert.equal(chartWords("line", shuffled.points), "From 4.1 in 2019 to 5.7 in 2024.");

  const peaked = shuffled.points.map((p, i) => (i === 3 ? { ...p, value: 9 } : p));
  assert.equal(chartWords("line", peaked), "From 4.1 in 2019 to 5.7 in 2024; highest 9 in 2022.");

  const months = chartPoints({ spec: { kind: "line", x: "m", y: "v" }, query: "", result: [
    { m: "2024-03-01", v: 1 }, { m: "2024-01-01", v: 2 }, { m: "2024-02-01", v: 3 }] });
  assert.deepEqual(months.points.map((p) => p.label), ["2024-01-01", "2024-02-01", "2024-03-01"]);
});

test("axis ticks are round steps from zero past the largest value", () => {
  assert.deepEqual(niceTicks([4.1, 5.7]), [0, 2, 4, 6]);
  assert.deepEqual(niceTicks([71.98, 31.88]), [0, 20, 40, 60, 80]);
  assert.deepEqual(niceTicks([-3, 9]), [-5, 0, 5, 10]);
  assert.deepEqual(niceTicks([0, 0]), [0]);
});

test("an as-of date reads at the precision the item has", () => {
  assert.equal(asOf("2025"), "2025");
  assert.equal(asOf("2025-06"), "Jun 2025");
  assert.equal(asOf("2026-03-03"), "3 Mar 2026");
});

test("formatCell groups amounts but not periods or codes", () => {
  assert.deepEqual(
    [["total_catch_kg", 23456.75], ["n", 1234], ["year", 2001], ["gaul_2_code", 51234], ["site", "Beira"], ["avg_kg", null]].map(
      ([c, v]) => formatCell(c as string, v as number | string | null),
    ),
    ["23,456.75", "1,234", "2001", "51234", "Beira", "—"],
  );
  assert.equal(columnWords("avg_catch_per_trip_kg"), "avg catch per trip kg");
});

test("matchedNames extracts deduplicated KB entity names from routes and ignores nothing found", () => {
  assert.deepEqual(
    matchedNames({
      routes: [
        { mode: "A", reason: "connections; names: Peskas, Mozambique" },
        { mode: "B", reason: "passages; names: Peskas, Kenya" },
      ],
    }),
    ["Peskas", "Mozambique", "Kenya"],
  );
  assert.deepEqual(matchedNames({ routes: [{ mode: "B", reason: "passages; names: nothing found" }] }), []);
  assert.deepEqual(matchedNames({ routes: [{ mode: "B", reason: "signal: impact/effect" }] }), []);
});
