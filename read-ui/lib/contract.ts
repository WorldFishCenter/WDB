/**
 * The WDB answer contract as the API sends it: a hand mirror of the wire form that
 * `wdb_contract/wire.py` writes. read-ui/fixtures/*.json are that form exactly (a pytest checks
 * them), so the UI's tests run on what the API sends.
 *
 * The honesty surface lives in the citation union: a claim's citation IS a *different artifact*
 * per mode, named by its `type`:
 *   A — a graph edge triple + EXTRACTED/INFERRED confidence
 *   B — a verbatim passage quote + its span
 *   C — the SQL + the result rows it computed
 *
 * `verdict` is the field that distinguishes a VERIFIED_NEGATIVE — "we checked the graph and it
 * records no connection", a correct answer — from an UNGROUNDED refusal. The two are identical
 * on every other field (no claims, no figures), so before `verdict` existed the UI could only
 * infer refusal from empty lists, and rendered Mode A's honest negative as "the knowledge base
 * doesn't cover this".
 */

export type Mode = "A" | "B" | "C";
export type Confidence = "EXTRACTED" | "INFERRED" | "";

/** What the answer actually determined (wdb_contract.Verdict). */
export type Verdict = "GROUNDED" | "VERIFIED_NEGATIVE" | "UNGROUNDED";

/**
 * Why a part could not be grounded — the stable key, distinct from its prose.
 * Branch on `code`; display `text`. Mirrors wdb_contract.UnansweredCode.
 */
export type UnansweredCode =
  | "NO_ENTITY_MATCH"
  | "NO_RELATIONSHIP"
  | "NOT_CONNECTED"
  | "CITE_CHECK_DOWNGRADE"
  | "NO_PASSAGE"
  | "THIN_RETRIEVAL"
  | "NO_COVERAGE"
  | "NO_CITABLE_PASSAGE"
  | "NO_TABLE_RESOLVED"
  | "NEEDS_DISAMBIGUATION"
  | "OUT_OF_BAND"
  | "EMPTY_RESULT"
  | "EXECUTION_FAILED"
  | "NO_RECORDED_REPLAY"
  | "UNSPECIFIED";

export interface UnansweredDetail {
  part: string;
  mode: Mode;
  code: UnansweredCode;
  detail: string;
  text: string; // "{part} — {detail}", the string `unanswered[]` carries
  candidates: string[]; // NEEDS_DISAMBIGUATION carries the sister tables here
}

/** Mode A citation — the graph edge that grounds the relationship. */
export interface CitationA {
  type: "A";
  source_file: string; // the original file name of the item that states the link
  note: string; // the link's supporting quote ("" if none)
  subject: string; // the edge triple, as the things' names
  relation: string;
  object: string;
  confidence: Confidence; // EXTRACTED (stated) | INFERRED (flagged, not hard fact)
  item?: string; // the item that states it
  title?: string; // that item's title
  as_of?: string; // when that item's content is from: YYYY, YYYY-MM or YYYY-MM-DD ("" if unknown)
}

/** Mode B citation — the passage span + verbatim quote. */
export interface CitationB {
  type: "B";
  source_file: string; // the original file name of the item
  note: string; // unused ("")
  location: string; // where in the item, e.g. "page 2"
  quote: string; // the verbatim passage text (the span) — the evidence
  nodes: string[]; // unused (empty)
  item?: string; // the item the passage is from
  title?: string; // that item's title
  as_of?: string; // when that item's content is from: YYYY, YYYY-MM or YYYY-MM-DD ("" if unknown)
}

/** Mode C citation — the exact query and the rows it returned (the computation IS the citation). */
export interface CitationC {
  type: "C";
  source_file: string; // the dataset's original file name
  note: string; // unused ("")
  sql: string; // the exact query
  result: Row[]; // the result row(s)
  item?: string; // the item queried
  title?: string; // that item's title
  as_of?: string; // when that item's content is from: YYYY, YYYY-MM or YYYY-MM-DD ("" if unknown)
  grain: string; // what one row of the dataset records ("" if unknown)
  assumptions: string[]; // what the query assumed to answer the question
}

export type Row = Record<string, string | number | boolean | null>;
export type Citation = CitationA | CitationB | CitationC;

export interface Claim {
  mode: Mode;
  text: string;
  citations: Citation[]; // ≥1 always (§6 r1: no claim without a citation)
}

/** A link in the associations payload (plain dicts). */
export interface Association {
  source: string;
  relation: string;
  target: string;
  confidence?: Confidence;
  confidence_score?: number;
  weight?: number;
  source_file?: string;
  source_location?: string | null;
}

/** A Mode-C figure — the chart spec ships with its own SQL and the rows it charts. */
export interface Figure {
  // kind "bar" (one category, one number; `top` bars drawn) or "line" (a date, month or year, one number)
  spec: { kind: string; x: string; y: string; top?: number; [k: string]: unknown };
  query: string;
  result: Row[];
}

export interface Route {
  mode: Mode;
  reason: string; // the signal that selected the mode (transparency)
}

/** A passage of an idea or proposal in the reader's scope (wdb_contract.Proposed): what it plans or
 * claims, not checked. Shown apart from the answer, never a source. */
export interface Proposed {
  item: string;
  title: string;
  authors: string[];
  date: string; // the date the item states ("" if none)
  quote: string; // the passage, verbatim
  location: string; // where in the item, e.g. "page 2"
  score: number; // the reranker's, best first
}

/** One whole answer, as a conversation turn carries it in `asked`. */
export interface RouterAnswer {
  question: string;
  answered: boolean; // false = full refusal (no claim, no figure)
  modes_fired: Mode[]; // modes routed-to
  modes_grounded: Mode[]; // modes that actually contributed a claim/figure
  routes: Route[];
  claims: Claim[];
  associations: Association[];
  figures: Figure[];
  unanswered: string[]; // parts no mode could ground — stated, never hidden (§6 r4)
  verdict: Verdict; // GROUNDED | VERIFIED_NEGATIVE | UNGROUNDED
  unanswered_detail: UnansweredDetail[]; // the same parts, with a code to branch on
  proposals?: Proposed[]; // what ideas say on it, apart (Mode B); absent from an API before it
}

// ---- narrowing: each citation names its type ----

export function isCitationA(c: Citation): c is CitationA {
  return c.type === "A";
}
export function isCitationB(c: Citation): c is CitationB {
  return c.type === "B";
}
export function isCitationC(c: Citation): c is CitationC {
  return c.type === "C";
}

/** Narrow or throw — use where the owning claim's mode already promises the shape. */
export function citationA(c: Citation): CitationA {
  if (!isCitationA(c)) throw new TypeError(`Expected a Mode-A citation, got ${c.type}`);
  return c;
}
export function citationB(c: Citation): CitationB {
  if (!isCitationB(c)) throw new TypeError(`Expected a Mode-B citation, got ${c.type}`);
  return c;
}
export function citationC(c: Citation): CitationC {
  if (!isCitationC(c)) throw new TypeError(`Expected a Mode-C citation, got ${c.type}`);
  return c;
}

/** The link a Mode-A claim states, when the claim is that link and nothing more (a listed
 *  connection, not a reasoned answer that cites it): its text is the link's names joined. */
export function statedLink(claim: Claim): CitationA | null {
  const [c, ...rest] = claim.citations;
  return c && !rest.length && isCitationA(c) && claim.text === `${c.subject} ${c.relation} ${c.object}` ? c : null;
}

export const MODE_LABEL: Record<Mode, string> = {
  A: "Graph fact",
  B: "Grounded passage",
  C: "Computed figure",
};

export const MODE_BLURB: Record<Mode, string> = {
  A: "A committed relationship in the knowledge graph",
  B: "A verbatim quote from a source document",
  C: "A number computed from data, with its query",
};

// ---- consulting (wdb_contract.Reply, architecture §7.1) ----

/** A reply's cited claim. It may cite claims of several modes: `mode` lists them ("BC"), and each
 * citation's shape is its own (narrow with the guards above, never by `mode`). */
export interface ReplyClaim {
  type: "claim";
  mode: string;
  text: string;
  citations: Citation[];
}

/** WDB's own words: never a knowledge-base fact, always shown marked as advice. */
export interface Advice {
  type: "advice";
  text: string;
}

export type ReplyPart = ReplyClaim | Advice;

/** An idea or proposal about the same things as the draft, the reader's own too: shown as an idea, never evidence. */
export interface RelatedIdea {
  item: string;
  title: string;
  by: string;
  shares: string[];
  /** The reader added it; absent from replies kept before it. */
  own?: boolean;
}

/** One consultation turn's reply: its parts in order (their texts joined are the reply) and its gaps.
 * An opening also says what WDB did with the draft (`notice`) and lists related ideas;
 * both are absent from replies kept before them. */
export interface Reply {
  parts: ReplyPart[];
  unanswered: string[];
  unanswered_detail: UnansweredDetail[];
  notice?: string;
  ideas?: RelatedIdea[];
  proposals?: Proposed[]; // what ideas say on the asks, apart; absent from an API before it
}
