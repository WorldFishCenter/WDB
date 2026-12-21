/**
 * Presentation helpers for the answer contract. They only re-shape what the API returned so it
 * reads well — a graph fact as subject–relation–object, `[n]` markers linked to their passages —
 * and never add, drop or reword a claim.
 */

import type { CitationB, Claim, Figure, Mode, Row, RouterAnswer } from "./contract";
import { isCitationA, isCitationB, isCitationC, statedLink } from "./contract";
import { citeKey } from "./consultFormat";

// ---- Mode A ----------------------------------------------------------------------------------

export interface Fact {
  subject: string;
  relation: string; // humanised: "shares data with"
  object: string;
  inferred: boolean;
  parsed: boolean; // false → show `subject` as the raw claim text
}

/** A Mode-A claim as a fact row: the link it states, or its own words when it is a reasoned answer. */
export function factOf(claim: Claim): Fact {
  const inferred = claim.citations.some((c) => isCitationA(c) && c.confidence === "INFERRED");
  const link = statedLink(claim);
  if (!link) return { subject: claim.text, relation: "", object: "", inferred, parsed: false };
  return { subject: link.subject, relation: humaniseRelation(link.relation), object: link.object, inferred, parsed: true };
}

export function humaniseRelation(relation: string): string {
  return relation.trim().replace(/_+/g, " ");
}

// ---- Mode C ----------------------------------------------------------------------------------

/** Split a sentence so its standalone numbers can be set in figures (31.88, 50422, 5) —
 *  digits glued to identifiers (gaul_1_name) stay text. */
export function splitNumbers(s: string): { text: string; num: boolean }[] {
  const out: { text: string; num: boolean }[] = [];
  const re = /(?<![\w.])\d[\d,]*(?:\.\d+)?(?![\w])/g;
  let last = 0;
  for (const m of s.matchAll(re)) {
    const i = m.index ?? 0;
    if (i > last) out.push({ text: s.slice(last, i), num: false });
    out.push({ text: m[0], num: true });
    last = i + m[0].length;
  }
  if (last < s.length) out.push({ text: s.slice(last), num: false });
  return out;
}

/** Group a long whole number for reading (50422 → 50,422); years and decimals stay as written. */
export function groupDigits(num: string): string {
  return /^\d{5,}$/.test(num) ? Number(num).toLocaleString("en") : num;
}

/** The value a computed statement reports ("… is 31.88 (computed over …)") — set as the figure,
 *  with the statement kept whole as its caption. Null when the statement names no single value. */
export function headlineNumber(statement: string): string | null {
  const m = statement.match(/\bis\s+(-?\d[\d,]*(?:\.\d+)?)(?![\w.])/);
  return m ? m[1] : null;
}

/** Where each margin note sits: at its marker's height, pushed down to clear the note above, then
 *  pulled up so the stack ends with the prose when it would run past it. Returns each note's top
 *  and the height the stack needs. */
export function stackNotes(anchors: number[], heights: number[], limit: number, gap = 16): { tops: number[]; end: number } {
  const tops = anchors.map((a) => Math.max(0, a));
  for (let i = 1; i < tops.length; i++) tops[i] = Math.max(tops[i], tops[i - 1] + heights[i - 1] + gap);
  let ceiling = limit;
  for (let i = tops.length - 1; i >= 0; i--) {
    tops[i] = Math.max(0, Math.min(tops[i], ceiling - heights[i]));
    ceiling = tops[i] - gap;
  }
  for (let i = 1; i < tops.length; i++) tops[i] = Math.max(tops[i], tops[i - 1] + heights[i - 1] + gap);
  const end = tops.length ? tops[tops.length - 1] + heights[heights.length - 1] : 0;
  return { tops, end };
}

/** Every marker that carries a margin note, in reading order: a passage's first marker (the full
 *  quote) and its first marker in each later section (a compact pointer back). */
export function marginEntries(linked: string): { n: number; occurrence: number; compact: boolean }[] {
  const out: { n: number; occurrence: number; compact: boolean }[] = [];
  for (const m of linked.matchAll(/\(#cite-(\d+)-(\d+)(-s)?\)/g)) {
    const occurrence = Number(m[2]);
    if (occurrence === 0 || m[3]) out.push({ n: Number(m[1]), occurrence, compact: Boolean(m[3]) });
  }
  return out;
}

// ---- Mode B: Markdown with [n] passage markers ----------------------------------------------

export const CITE_PREFIX = "#cite-";

/** Turn `[3]` into a Markdown link the renderer draws as a passage marker:
 *  `#cite-3-0` for a passage's first marker (it carries the full note), `#cite-3-2-s` for its
 *  first marker in a later section (a compact note pointing back), `#cite-3-1` for any other.
 *  Sections are split at Markdown headings and rules. Only numbers that name a real citation are
 *  linked; `[3](url)` links are left alone. */
export function linkCitations(markdown: string, citationCount: number): string {
  const seen = new Map<number, number>();
  let inSection = new Set<number>();
  return markdown
    .split("\n")
    .map((line) => {
      if (/^\s{0,3}(#{1,6}\s|(-{3,}|\*{3,}|_{3,})\s*$)/.test(line)) inSection = new Set();
      return line.replace(/\[(\d+)\](?!\()/g, (whole, n: string) => {
        const k = Number(n);
        if (k < 1 || k > citationCount) return whole;
        const occurrence = seen.get(k) ?? 0;
        seen.set(k, occurrence + 1);
        const sectionFirst = occurrence > 0 && !inSection.has(k);
        inSection.add(k);
        return `[${n}](${CITE_PREFIX}${n}-${occurrence}${sectionFirst ? "-s" : ""})`;
      });
    })
    .join("\n");
}

/** Mode B's claims as the one text they were written as: each is a stretch of the answer, so its
 *  passages are numbered once across the answer and its markers set where it ends. A stretch kept
 *  trimmed (its line break lost before a list item or heading), or opening with the full stop that
 *  closes the one before, still reads as one text.
 *  Markers a stretch already carries (answers written with [n] in the text) number its own passages. */
export function writtenAnswer(claims: Claim[]): { markdown: string; passages: CitationB[] } {
  const passages: CitationB[] = [];
  const index = new Map<string, number>();
  let markdown = "";
  for (const claim of claims) {
    const nums = claim.citations.filter(isCitationB).map((c) => {
      const k = citeKey(c);
      if (!index.has(k)) index.set(k, passages.push(c));
      return index.get(k)!;
    });
    let text = claim.text;
    const closing = markdown ? (text.match(/^[.,;:!?)\]”’]+(?!\()/)?.[0] ?? "") : "";
    if (closing) {
      markdown = markdown.replace(/((?:\[\d+\])*)(\s*)$/, (_, marks: string, ws: string) => closing + marks + ws);
      text = text.slice(closing.length);
    }
    const own = /\[\d+\](?!\()/.test(text);
    text = own
      ? text.replace(/\[(\d+)\](?!\()/g, (w, k: string) => (nums[Number(k) - 1] ? `[${nums[Number(k) - 1]}]` : w))
      : text.replace(/\s*$/, (ws) => [...new Set(nums)].map((n) => `[${n}]`).join("") + ws);
    if (markdown && !/\s$/.test(markdown) && !/^\s/.test(text))
      markdown += /^#{1,6}\s/.test(text) ? "\n\n" : /^([-*+]|\d+[.)])\s/.test(text) ? "\n" : " ";
    markdown += text;
  }
  return { markdown, passages };
}

/** Read a marker href back: `#cite-3-2-s` → passage 3, its third marker, first in its section. */
export function parseCiteHref(
  href: string | undefined,
): { n: number; occurrence: number; sectionFirst: boolean } | null {
  const m = href?.match(/^#cite-(\d+)-(\d+)(-s)?$/);
  return m ? { n: Number(m[1]), occurrence: Number(m[2]), sectionFirst: Boolean(m[3]) } : null;
}

/** The passage numbers a Markdown answer actually cites, in first-use order. */
export function citedNumbers(markdown: string, citationCount: number): number[] {
  const seen: number[] = [];
  for (const m of markdown.matchAll(/\[(\d+)\](?!\()/g)) {
    const k = Number(m[1]);
    if (k >= 1 && k <= citationCount && !seen.includes(k)) seen.push(k);
  }
  return seen;
}

/** A verbatim passage, made readable: Markdown heading and emphasis marks dropped, whitespace
 *  collapsed. */
export function cleanQuote(quote: string): string {
  return quote
    .replace(/!?\[([^\]]*)\]\([^)]*\)/g, "$1") // a link or picture keeps only its words
    .replace(/^#{1,6}\s+/gm, "")
    .replace(/\*\*|__|`/g, "")
    .replace(/\s+/g, " ")
    .trim();
}

// ---- Whole-answer summary --------------------------------------------------------------------

export interface Coverage {
  passages: number; // Mode B's distinct passages
  computed: number; // Mode C claims + figures
  links: number; // Mode A claims
  missing: number; // unanswered parts
}

export function coverage(answer: RouterAnswer): Coverage {
  let computed = 0;
  let links = 0;
  for (const c of answer.claims) {
    if (c.mode === "C") computed += c.citations.some(isCitationC) ? 1 : 0;
    else if (c.mode !== "B") links += 1;
  }
  // A chart illustrates its computed claim; count it only when it arrives on its own.
  computed = Math.max(computed, answer.figures.length);
  const passages = writtenAnswer(answer.claims.filter((c) => c.mode === "B")).passages.length;
  return { passages, computed, links, missing: answer.unanswered.length };
}

export interface ChartPoint {
  label: string;
  value: number;
  at: number; // where a line point sits along x: the year, the date's time, or its place in order
}

/** A figure's rows as its chart draws them: bars largest first and only the top `spec.top` (the
 * rest stay in the table), a line in time order. Rows without a number are not drawn. */
export function chartPoints(figure: Figure): { kind: "bar" | "line"; points: ChartPoint[]; rest: number } {
  const { x, y, kind, top } = figure.spec;
  const all = figure.result
    .map((r) => ({ label: r[x] == null ? "—" : String(r[x]), value: r[y], raw: r[x] }))
    .filter((p): p is { label: string; value: number; raw: Row[string] } => typeof p.value === "number");
  if (kind === "line") {
    const times = all.map((p) => (typeof p.raw === "number" ? p.raw : Date.parse(String(p.raw))));
    const timed = times.every(Number.isFinite);
    const points = all
      .map((p, i) => ({ label: p.label, value: p.value, at: timed ? times[i] : i }))
      .sort((a, b) => a.at - b.at);
    return { kind, points, rest: 0 };
  }
  const sorted = all.map((p) => ({ label: p.label, value: p.value, at: 0 })).sort((a, b) => b.value - a.value || a.label.localeCompare(b.label)); // the Overview's order
  const shown = typeof top === "number" ? sorted.slice(0, top) : sorted;
  return { kind: "bar", points: shown, rest: sorted.length - shown.length };
}

/** The chart's main values in words, so a reader who cannot see it reads them too. */
export function chartWords(kind: "bar" | "line", points: ChartPoint[]): string {
  if (points.length === 0) return "";
  const v = (p: ChartPoint) => formatNumber(p.value);
  const high = points.reduce((m, p) => (p.value > m.value ? p : m));
  if (kind === "bar") {
    const low = points[points.length - 1];
    return `${high.label} is highest at ${v(high)}, ${low.label} lowest at ${v(low)}.`;
  }
  const [first, last] = [points[0], points[points.length - 1]];
  const peak = high === first || high === last ? "" : `; highest ${v(high)} in ${high.label}`;
  return `From ${v(first)} in ${first.label} to ${v(last)} in ${last.label}${peak}.`;
}

/** Round axis ticks from zero (or below it) past the largest value: steps of 1, 2 or 5 × 10ⁿ. */
export function niceTicks(values: number[], count = 4): number[] {
  const lo = Math.min(0, ...values);
  const hi = Math.max(0, ...values);
  if (hi === lo) return [lo];
  const raw = (hi - lo) / count;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 5, 10].map((m) => m * mag).find((s) => s >= raw) as number;
  const ticks: number[] = [];
  for (let t = Math.floor(lo / step) * step; t < hi + step; t += step) ticks.push(Number(t.toPrecision(12)));
  return ticks;
}

export function formatNumber(n: number): string {
  return Number.isInteger(n) ? n.toLocaleString("en") : n.toLocaleString("en", { maximumFractionDigits: 2 });
}

/** A result cell as a reader expects it: numbers grouped (24,916.75), except in a column naming a
 *  period or a code, where 1995 and 1012 are labels, not amounts. */
export function formatCell(column: string, value: Row[string]): string {
  if (value === null || value === undefined) return "—";
  // ponytail: the column's name decides; a label column named otherwise (e.g. "site_no") gets grouped
  const label = /(^|_)(year|month|quarter|week|date|day|code|id)(_|$)/i.test(column);
  return typeof value === "number" && !label ? formatNumber(value) : String(value);
}

/** A result column's name in words: avg_catch_per_trip_kg → avg catch per trip kg. */
export function columnWords(column: string): string {
  return column.replace(/_+/g, " ").trim();
}

export function plural(n: number, one: string, many = `${one}s`): string {
  return `${n.toLocaleString("en")} ${n === 1 ? one : many}`;
}

export function fileName(path: string): string {
  return path.split("/").pop() || path;
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** An item's "as of" date (`Item.as_of`: YYYY, YYYY-MM or YYYY-MM-DD) at the precision it has. */
export function asOf(date: string): string {
  const [y, m, d] = date.split("-");
  if (!m) return y;
  return `${d ? `${Number(d)} ` : ""}${MONTHS[Number(m) - 1]} ${y}`;
}

export const MODE_WORD: Record<Mode, string> = {
  A: "Graph link",
  B: "From documents",
  C: "Computed from data",
};

/** Known KB entity names the router matched on an answer's routes, deduplicated in order. */
export function matchedNames(answer: Pick<RouterAnswer, "routes">): string[] {
  const seen = new Set<string>();
  for (const r of answer.routes) {
    const i = r.reason.indexOf("names:");
    if (i < 0) continue;
    const raw = r.reason.slice(i + "names:".length).trim();
    if (!raw || raw.toLowerCase() === "nothing found") continue;
    for (const part of raw.split(",")) {
      const name = part.trim();
      if (name) seen.add(name);
    }
  }
  return [...seen];
}
