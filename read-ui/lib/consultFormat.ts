/**
 * A consultation reply as text (architecture §7.1): its citations numbered once in order of first
 * use, and its paragraphs as runs of claim and advice. The copy a person takes away is the server's
 * (`wdb_api.export`).
 */

import { isCitationA, isCitationB, type Citation, type ReplyPart } from "./contract";

/** What makes two citations the same source: the item and the exact place, link or query in it. */
export function citeKey(c: Citation): string {
  const where = isCitationA(c) ? `${c.subject}|${c.relation}|${c.object}` : isCitationB(c) ? `${c.location}|${c.quote}` : c.sql;
  return `${c.item ?? c.source_file}|${where}`;
}

/** Every distinct citation, numbered from 1 in order of first use, and each part's numbers. */
export function numberCitations(parts: ReplyPart[]): { refs: Citation[]; nums: number[][] } {
  const index = new Map<string, number>();
  const refs: Citation[] = [];
  const nums = parts.map((p) =>
    p.type === "advice"
      ? []
      : [...new Set(p.citations.map((c) => {
          const k = citeKey(c);
          if (!index.has(k)) {
            refs.push(c);
            index.set(k, refs.length);
          }
          return index.get(k)!;
        }))],
  );
  return { refs, nums };
}

export interface Segment {
  text: string;
  advice: boolean;
  nums: number[]; // on the segment that ends a claim: its references
}

/** The reply as paragraphs (split at blank lines), each a run of segments. */
export function paragraphs(parts: ReplyPart[], nums: number[][]): Segment[][] {
  const out: Segment[][] = [[]];
  parts.forEach((p, i) => {
    const pieces = p.text.split(/\n[ \t]*\n\s*/);
    const last = pieces.reduce((at, piece, j) => (piece.trim() ? j : at), -1);
    pieces.forEach((piece, j) => {
      if (j > 0) out.push([]);
      if (piece.trim()) out[out.length - 1].push({ text: piece, advice: p.type === "advice", nums: j === last ? nums[i] : [] });
    });
  });
  return out.filter((para) => para.length > 0);
}

/** A claim's source numbers as markers: a run of three or more consecutive numbers is one range
 *  ([3, 42] for 3 to 42), so a claim resting on many sources is not a wall of markers. */
export function markerRuns(nums: number[]): [number, number][] {
  const runs: [number, number][] = [];
  for (const n of nums) {
    const last = runs.at(-1);
    if (last && n === last[1] + 1) last[1] = n;
    else runs.push([n, n]);
  }
  return runs.flatMap(([a, b]) => (b - a >= 2 ? [[a, b] as [number, number]] : Array.from({ length: b - a + 1 }, (_, i) => [a + i, a + i] as [number, number])));
}
