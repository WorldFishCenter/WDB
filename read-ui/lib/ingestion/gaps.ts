/**
 * The gaps the auto-draft leaves for a person to fill (wdb_ingest/drafting.py writes them):
 * "One row = …" for the grain, "(… — review)" for a column meaning or key concept, and an
 * "(Auto-drafted …)" remark on the summary. The UI shows a placeholder as an empty field to fill
 * and the summary without its remark; whatever a person has not filled, edited or confirmed keeps
 * its placeholder or remark on save, so the server copy stays honestly unreviewed.
 */

import type { DraftedNote } from "./types";

export function isPlaceholder(text: string | null | undefined): boolean {
  const t = (text ?? "").trim();
  return /^One row = …/.test(t) || /^\(.*—\s*review\)$/.test(t);
}

export function isUnreviewedSummary(text: string | null | undefined): boolean {
  return /\(Auto-drafted/.test(text ?? "");
}

/** The summary without the drafter's "(Auto-drafted …)" remark. */
export function withoutRemark(text: string): string {
  return text.replace(/\s*\(Auto-drafted[^)]*\)\s*$/, "").trim();
}

/** Is the summary still the draft's, untouched and unconfirmed? */
export function summaryUnreviewed(edited: string, original: string, confirmed: boolean): boolean {
  return !confirmed && isUnreviewedSummary(original) && edited.trim() === withoutRemark(original);
}

/** The editable copy: placeholders blanked so the field shows its prompt instead. */
export function toEditable(note: DraftedNote): DraftedNote {
  return {
    ...note,
    summary: withoutRemark(note.summary),
    grain: note.grain !== undefined && isPlaceholder(note.grain) ? "" : note.grain,
    columns: note.columns?.map((c) => ({ ...c, meaning: isPlaceholder(c.meaning) ? "" : c.meaning })),
    keyConcepts: note.keyConcepts?.filter((k) => !isPlaceholder(k)),
  };
}

/** Back to the server shape: what was typed, and the original placeholder wherever a gap stayed empty. */
export function fromEditable(edited: DraftedNote, original: DraftedNote, summaryConfirmed = false): DraftedNote {
  const blank = (s?: string) => !s || !s.trim();
  const concepts = (edited.keyConcepts ?? []).map((k) => k.trim()).filter(Boolean);
  return {
    ...edited,
    summary: summaryUnreviewed(edited.summary, original.summary, summaryConfirmed) ? original.summary : edited.summary,
    grain: blank(edited.grain) && isPlaceholder(original.grain) ? original.grain : edited.grain,
    columns: edited.columns?.map((c, i) => {
      const was = original.columns?.[i]?.meaning;
      return blank(c.meaning) && isPlaceholder(was) ? { ...c, meaning: was! } : c;
    }),
    keyConcepts:
      edited.keyConcepts === undefined
        ? undefined
        : concepts.length === 0 && (original.keyConcepts ?? []).some(isPlaceholder)
          ? original.keyConcepts
          : concepts,
    relatedFiles: edited.relatedFiles.map((l) => l.trim()).filter(Boolean),
  };
}

/** How many parts of a note still hold the draft's placeholders. */
export function countGaps(note: DraftedNote): number {
  let n = 0;
  if (isUnreviewedSummary(note.summary)) n += 1;
  if (note.template === "A" && isPlaceholder(note.grain)) n += 1;
  n += (note.columns ?? []).filter((c) => isPlaceholder(c.meaning)).length;
  if (note.template === "B" && (note.keyConcepts ?? []).every(isPlaceholder)) n += 1;
  return n;
}

/** A value domain in plain words: "6 distinct ∈ {a, b}" → "6 values: a, b"; ranges read "from … to …". */
export function plainDomain(domain: string): string {
  return domain
    .replace(/^(\d+) distinct ∈ \{(.*)\}/, (_, n: string, v: string) => `${n} ${n === "1" ? "value" : "values"}: ${v}`)
    .replace(/^identifier — (\d+) distinct \(e\.g\. (.*)\)/, "$1 different values, for example $2")
    .replace(/^range (\S+)–(\S+)/, "from $1 to $2")
    .replace(/^(\S+) → (\S+)/, "from $1 to $2")
    .replace(/^constant — /, "always ");
}
