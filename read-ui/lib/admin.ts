/**
 * Admin operations over `/api/core/*`: review queue, freshness checks, duplicates, thing merges,
 * permanent erasure, and rated-turn feedback.
 */

import { cachedQuery, call } from "./coreClient";
import type { Feedback, Turn } from "./conversations";
import type { Item, Row, Thing } from "./items";

export interface AdminCounts {
  review: number;
  duplicates: number | null;
  duplicates_stale: boolean;
}

export const adminCountsQuery = () => cachedQuery<AdminCounts>("/admin/counts", "admin");
export const adminCounts = () => adminCountsQuery().fetch();

/** A thing on the Duplicates page, carrying how many items mention it. */
export type DuplicateThing = Thing & { items?: number };
/** Two things that may be one (T51): a name in common (folded), how alike they are in meaning (0–1), and optional review note. */
export interface ThingPair { a: DuplicateThing; b: DuplicateThing; name: string | null; alike: number; reason?: string }
/** Two items that may be one: the share of their wording and of their summaries in common (0–1). */
export interface ItemPair { a: Item; b: Item; text: number; summary: number }
/** An admin's merge of two things that stands: `kept` is gone too if it was erased since. */
export interface ThingMerge { id: string; kept: Thing | null; gone: { name: string; category: string }; at: string }
/** A pair an admin marked as not duplicates (kept apart, hidden from counts). */
export interface DismissedPair {
  id: string;
  kind: "thing" | "item";
  a: { id: string; name: string; category?: string };
  b: { id: string; name: string; category?: string };
  at: string;
}
export interface Duplicates { things: ThingPair[]; items: ItemPair[]; merged: ThingMerge[]; dismissed?: DismissedPair[] }

export const duplicatesQuery = () => cachedQuery<Duplicates>("/duplicates", "admin");
export const duplicates = () => duplicatesQuery().fetch();

/** `keep` stays; `other` goes, and its names, codes and connections move to `keep`. */
export const mergeThings = (keep: string, other: string) =>
  call<{ merge: string }>(`/things/${keep}/merge`, { method: "POST", body: { other }, invalidates: ["items", "admin"] });

export const undoMerge = (mergeId: string) =>
  call(`/merges/${mergeId}/undo`, { method: "POST", invalidates: ["items", "admin"] });

/** Mark a candidate pair as not duplicates so both stay and the pair leaves the queue. */
export const dismissDuplicate = (kind: "thing" | "item", a: string, b: string) =>
  call<{ dismissed: string }>("/duplicates/dismiss", { method: "POST", body: { kind, a, b }, invalidates: ["admin"] });

export const undismissDuplicate = (dismissalId: string) =>
  call<{ restored: string }>(`/duplicates/dismiss/${encodeURIComponent(dismissalId)}`, {
    method: "DELETE",
    invalidates: ["admin"],
  });

/** Remove a misplaced alias from a thing (admin only). */
export const removeThingAlias = (thingId: string, alias: string) =>
  call<{ thing: Thing }>(`/things/${thingId}/aliases?alias=${encodeURIComponent(alias)}`, {
    method: "DELETE",
    invalidates: ["items", "admin"],
  });

/**
 * Admin: when the weekly check last ran (null before its first run), the links it found changed or
 * could not reach, and the new versions people uploaded in the last 30 days, with who and when.
 */
export const refreshes = () =>
  call<{ last: string | null; items: Row[]; uploaded: (Row & { uploaded: { at: string; name: string; actor: string } })[] }>(
    "/refreshes",
    { tag: "admin" },
  );

/** Admin: items waiting for review, deleted ones, or the ones being read. */
export const reviewQueue = (state: "pending" | "deleted" | "processing" = "pending") =>
  call<Row[]>(`/review?state=${state}`, { tag: "admin" });

/** Admin: read again the items left being read for over an hour; returns their ids. */
export const requeueStuck = () =>
  call<{ requeued: string[] }>("/requeue", { method: "POST", invalidates: ["items", "admin"] });

/** Admin: remove a deleted item for good. */
export const eraseItem = (id: string) =>
  call(`/items/${id}`, { method: "DELETE", invalidates: ["items", "admin"] });

// ---- rated turns (T47) ----

/** A rated turn as an admin reads it: the turn alone, without its conversation, owner or draft. */
export type Rated = Omit<Turn, "brought" | "feedback"> & { conversation: string; turn: number; feedback: Feedback };

export const ratedTurns = () => call<Rated[]>("/feedback", { tag: "admin" });
export const flagTurn = (r: Rated, scorecard: boolean) =>
  call<{ scorecard: boolean }>(`/feedback/${r.conversation}/${r.turn}`, {
    method: "PATCH",
    body: { scorecard },
    invalidates: ["admin"],
  });
