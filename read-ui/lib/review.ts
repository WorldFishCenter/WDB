/** The review queue's filters and counts, kept apart from the page so they can be tested. */

import type { ItemType } from "./items";

/** The fields of a queue row these need (a Row has them all). */
export interface Queued {
  type: ItemType | null;
  owner: string;
  owner_name: string;
  history: { at: string }[];
}

export type Since = "any" | "week" | "month" | "older";
export const SINCE_LABEL: Record<Since, string> = {
  any: "Any time",
  week: "In the last 7 days",
  month: "In the last 30 days",
  older: "Over 30 days ago",
};

export interface Filters {
  type: ItemType | "";
  who: string; // an owner id, or "" for anyone
  since: Since;
}
export const NO_FILTERS: Filters = { type: "", who: "", since: "any" };

const DAY = 86_400_000;
/** When it reached its current state: shared, deleted, or started being read. */
export const movedAt = (r: Queued) => Date.parse(r.history[r.history.length - 1].at);

export function matches(r: Queued, f: Filters, now = Date.now()): boolean {
  const age = now - movedAt(r);
  return (
    (!f.type || r.type === f.type) &&
    (!f.who || r.owner === f.who) &&
    (f.since === "any" || (f.since === "week" ? age <= 7 * DAY : f.since === "month" ? age <= 30 * DAY : age > 30 * DAY))
  );
}

/** The values a filter can take in this queue, each with how many rows have it, by name. */
export function choices<T extends Queued>(rows: T[], key: (r: T) => string, label: (r: T) => string) {
  const seen = new Map<string, { value: string; label: string; n: number }>();
  for (const r of rows) {
    const k = key(r);
    if (!k) continue;
    const c = seen.get(k) ?? { value: k, label: label(r), n: 0 };
    c.n++;
    seen.set(k, c);
  }
  return [...seen.values()].sort((a, b) => a.label.localeCompare(b.label));
}

/** As the API's `/requeue` (its `minutes` default): an attempt takes at most 15, so an hour is stuck. */
export const STUCK_MINUTES = 60;
export const stuck = <T extends Queued>(reading: T[], now = Date.now()) =>
  reading.filter((r) => now - movedAt(r) > STUCK_MINUTES * 60_000);

export interface BatchApprovalFailure {
  id: string;
  name: string;
  error: string;
}

export interface BatchApprovalResult {
  approvedCount: number;
  failed: BatchApprovalFailure[];
  remainingIds: Set<string>;
  outcome: string;
}

/**
 * Approve each selected row independently so one failure never cancels the rest; returns the
 * failed items (kept selected for retry) and the plain-words outcome message.
 */
export async function approveBatch<T extends { id: string }>(
  rows: T[],
  nameOf: (row: T) => string,
  approve: (id: string) => Promise<unknown>,
): Promise<BatchApprovalResult> {
  const results = await Promise.allSettled(rows.map((r) => approve(r.id)));
  const failed: BatchApprovalFailure[] = [];
  for (let i = 0; i < rows.length; i++) {
    const res = results[i];
    if (res.status === "rejected") {
      failed.push({
        id: rows[i].id,
        name: nameOf(rows[i]),
        error: res.reason instanceof Error ? res.reason.message : String(res.reason),
      });
    }
  }
  const approvedCount = rows.length - failed.length;
  const noun = approvedCount === 1 ? "item" : "items";
  const outcome = approvedCount
    ? `${approvedCount} ${noun} approved: everyone in the organisation can now see ${approvedCount === 1 ? "it" : "them"}.`
    : "";
  return {
    approvedCount,
    failed,
    remainingIds: new Set(failed.map((f) => f.id)),
    outcome,
  };
}
