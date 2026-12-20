/**
 * Typed client for adding and reviewing on the new core (`wdb_api.items`), through the same-origin
 * `/api/core/*` proxy. The server decides who may see and do what; `can` on an item page says so.
 */

export type ItemState = "processing" | "private" | "pending" | "returned" | "org" | "failed" | "retired" | "deleted";
export type Kind = "document" | "dataset" | "note" | "idea";
/** What an item is (T29), as `wdb_store.models.ItemType`; the order people see in the picker. */
export const TYPES = [
  "scientific paper", "report", "proposal", "presentation", "protocol or manual", "dataset",
  "code repository", "application or website", "project", "note", "idea", "other",
] as const;
export type ItemType = (typeof TYPES)[number];

export interface HistoryEntry {
  state: ItemState;
  at: string;
  actor: string;
  note: string | null;
  name: string;
}

export interface Item {
  id: string;
  owner: string;
  owner_name: string;
  state: ItemState;
  visibility: "hidden" | "private" | "org";
  share: boolean;
  kind: Kind | null; // internal: follows the type
  title: string;
  summary: string;
  authors: string[];
  date: string | null;
  file: string | null;
  text: string | null;
  url: string | null;
  // A dataset's grain: what one row records; grain_by is who confirmed it ("" while WDB drafted it).
  grain: string | null;
  grain_by: string;
  table: object[] | null; // a dataset's columns
  // type_by is who chose it ("" while it is WDB's).
  type: ItemType | null;
  type_by: string;
  // When the content is from (the source's date, else when WDB read it), and when WDB received it.
  as_of: string;
  source_date: string | null;
  received: string;
  versions: Version[]; // earlier content, oldest first (an item page only; lists leave them out)
  refresh: { at?: string; outcome?: "unchanged" | "changed" | "failed"; note?: string }; // a link's last weekly check
  history: HistoryEntry[];
}

/** An item's earlier content, replaced by a new version: kept, never used for answers. */
export interface Version {
  file: string | null;
  source_date: string | null;
  received: string;
  replaced: string;
}

/** What the reader may do with the item now, as the gate decides it (`wdb_store.gate.allowed`). */
export interface Can {
  edit: boolean;
  share: boolean;
  review: boolean;
  retry: boolean; // read a failed item again
  revise: boolean; // upload a new version of its file
  consult: boolean;
  delete: boolean;
  restore: boolean; // undo a deletion (admin)
  erase: boolean; // remove a deleted item for good (admin)
  download: boolean; // its original: the stored file, or a link's source
}

/** An item in a list (yours, the review queue), with what the reader may do with it. */
export type Row = Item & { can: Can };

export interface Thing {
  id: string;
  category: string;
  name: string;
  aliases: string[];
  codes: string[];
  description: string;
  visibility: "private" | "org";
}

export interface Link {
  id: string;
  subject: string;
  relation: string;
  object: string;
  quote: string;
  basis: "extracted" | "inferred" | "curated";
  // A curated link's why, who added it and when (empty for a link WDB found).
  note: string;
  author_name: string;
  at: string;
}

/** A connection a person adds to an item: thing —relation→ thing, and why. */
export interface CuratedInput {
  subject: string;
  relation: string;
  object: string;
  note: string;
}

export interface Merge {
  id: string;
  thing: string;
  mention: { name: string; category: string };
  method: "code" | "name" | "model";
  at: string;
  applied: boolean;
}

export interface ItemPage {
  item: Item;
  links: (Link & { can_remove: boolean })[];
  things: Record<string, Thing>;
  merges: Merge[];
  can: Can;
}

export type AddInput =
  | { kind: "file"; share: boolean; file: File }
  | { kind: "link"; share: boolean; url: string }
  | { kind: "note" | "idea"; share: boolean; text: string };

export const BASE = "/api/core";

/** Where an item's original opens: a link's source, else its file, which the API saves under its own name. */
export const originalHref = (item: Pick<Item, "id" | "url">) => item.url || `${BASE}/items/${item.id}/original`;

/**
 * This tab's last reply to each read, kept per signed-in user so a page can show it at once while
 * the fresh one loads (`lastSeen`). Any change made through `call` forgets them all.
 */
const kept = new Map<string, { text: string; body: unknown }>();
const inflight = new Map<string, Promise<unknown>>();
const mutationListeners = new Set<() => void>();
let currentUserId: string | null | undefined = undefined;
export const setCurrentUserId = (id: string | null) => {
  if (currentUserId !== undefined && currentUserId !== id) {
    kept.clear();
    inflight.clear();
  }
  currentUserId = id;
};
export const onMutation = (fn: () => void) => {
  mutationListeners.add(fn);
  return () => {
    mutationListeners.delete(fn);
  };
};
const keyOf = (path: string) => {
  const user =
    currentUserId !== undefined
      ? currentUserId
      : (globalThis as { Clerk?: { user?: { id: string } | null } }).Clerk?.user?.id;
  return user && `${user} ${path}`;
};
export const lastSeen = <T>(path: string): T | undefined => {
  const key = keyOf(path);
  return (key ? kept.get(key)?.body : undefined) as T | undefined;
};

export async function call<T>(path: string, init?: { method: string; body?: unknown }): Promise<T> {
  const method = init?.method ?? "GET";
  const key = method === "GET" ? keyOf(path) : undefined;
  if (key) {
    const existing = inflight.get(key);
    if (existing) return existing as Promise<T>;
  }

  const run = (async () => {
    const res = await fetch(`${BASE}${path}`, {
      method,
      cache: "no-store",
      headers: init?.body === undefined ? undefined : { "content-type": "application/json" },
      body: init?.body === undefined ? undefined : JSON.stringify(init.body),
    });
    if (method !== "GET") {
      kept.clear();
      inflight.clear();
    }
    const text = await res.text();
    let body = null;
    try {
      body = JSON.parse(text);
    } catch {}
    if (!res.ok) {
      const detail = body?.detail ?? body?.error;
      throw new Error(typeof detail === "string" ? detail : `Request failed (${res.status}).`);
    }
    if (method !== "GET") {
      mutationListeners.forEach((fn) => fn());
      return body as T;
    }
    if (!key) return body as T;
    // The same reply as last time is the same object: a page given it again does not draw again.
    const before = kept.get(key);
    if (before?.text === text) return before.body as T;
    kept.set(key, { text, body });
    return body as T;
  })();

  if (key) {
    inflight.set(key, run);
    const clear = () => {
      if (inflight.get(key) === run) inflight.delete(key);
    };
    run.then(clear, clear);
  }
  return run;
}

export async function sha256(file: File): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", await file.arrayBuffer());
  return "sha256:" + Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, "0")).join("");
}

/** Add something; returns the item to open (an existing one when the user already has this content). */
export async function addItem(input: AddInput): Promise<{ item: Item; new: boolean }> {
  if (input.kind === "file") return addFile(input.file, input.share);
  const { kind, share } = input;
  const body = kind === "link" ? { kind, share, url: input.url } : { kind, share, text: input.text };
  return call("/items", { method: "POST", body });
}

/**
 * The steps of adding a file that went through. A retry passes them back and resumes after them:
 * adding the same file again would return the item already made, with no upload URL, and it would
 * wait for its file forever.
 */
export interface FileSteps {
  added?: { item: Item; new: boolean; upload_url: string | null };
  uploaded?: boolean;
}

export async function addFile(file: File, share: boolean, steps: FileSteps = {}): Promise<{ item: Item; new: boolean }> {
  steps.added ??= await call<NonNullable<FileSteps["added"]>>("/items", {
    method: "POST",
    body: {
      kind: "file", share, name: file.name, hash: await sha256(file), size: file.size,
      content_type: file.type, origin: window.location.origin,
    },
  });
  const { item, upload_url } = steps.added;
  if (upload_url) {
    if (!steps.uploaded) {
      // Straight to storage, through the upload session the API opened for this one file.
      const put = await fetch(upload_url, { method: "PUT", body: file });
      if (!put.ok) throw new Error(`The upload failed (${put.status}). Try again.`);
      steps.uploaded = true;
    }
    await call(`/items/${item.id}/uploaded`, { method: "POST" });
  }
  return { item, new: steps.added.new };
}

/**
 * Upload a new version of an item's file: it becomes current once uploaded and WDB reads it again.
 * The same file uploaded before (an interrupted try) is not sent twice.
 */
export async function uploadVersion(id: string, file: File): Promise<{ item: Item }> {
  const hash = await sha256(file);
  const { file: name, upload_url } = await call<{ file: string; upload_url: string | null }>(`/items/${id}/versions`, {
    method: "POST",
    body: { name: file.name, hash, size: file.size, content_type: file.type, origin: window.location.origin },
  });
  if (upload_url) {
    const put = await fetch(upload_url, { method: "PUT", body: file });
    if (!put.ok) throw new Error(`The upload failed (${put.status}). Try again.`);
  }
  return call(`/items/${id}/versions/uploaded`, { method: "POST", body: { file: name, hash } });
}

/**
 * Admin: when the weekly check last ran (null before its first run), the links it found changed or
 * could not reach, and the new versions people uploaded in the last 30 days, with who and when.
 */
export const refreshes = () =>
  call<{ last: string | null; items: Row[]; uploaded: (Row & { uploaded: { at: string; name: string; actor: string } })[] }>(
    "/refreshes",
  );
/** Admin: items waiting for review, deleted ones, or the ones being read. */
export const reviewQueue = (state: "pending" | "deleted" | "processing" = "pending") => call<Row[]>(`/review?state=${state}`);
export const itemPage = (id: string) => call<ItemPage>(`/items/${id}`);
export const editItem = (id: string, fields: Partial<Pick<Item, "title" | "summary" | "grain" | "type">>) =>
  call<{ item: Item }>(`/items/${id}`, { method: "PATCH", body: fields });
export const moveItem = (id: string, action: "share" | "approve" | "return" | "retry" | "delete" | "restore", note?: string) =>
  call<{ item: Item }>(`/items/${id}/${action}`, { method: "POST", body: { note: note ?? null } });
/** Admin: read again the items left being read for over an hour; returns their ids. */
export const requeueStuck = () => call<{ requeued: string[] }>("/requeue", { method: "POST" });
export const removeLink = (id: string, linkId: string) =>
  call(`/items/${id}/links/${linkId}`, { method: "DELETE" });
/** Undo a removal: the link comes back as it was. */
export const restoreLink = (id: string, linkId: string) =>
  call(`/items/${id}/links/${linkId}/restore`, { method: "POST" });
export const linkableThings = (id: string, q: string) =>
  call<Thing[]>(`/items/${id}/things?q=${encodeURIComponent(q)}`);
export const addLink = (id: string, link: CuratedInput) =>
  call(`/items/${id}/links`, { method: "POST", body: link });
export const editLink = (id: string, linkId: string, link: CuratedInput) =>
  call(`/items/${id}/links/${linkId}`, { method: "PATCH", body: link });
/** Admin: remove a deleted item for good. */
export const eraseItem = (id: string) => call(`/items/${id}`, { method: "DELETE" });
export const undoMerge = (mergeId: string) => call(`/merges/${mergeId}/undo`, { method: "POST" });

/** Two things that may be one (T51): a name in common (folded), and how alike they are in meaning (0–1). */
export interface ThingPair { a: Thing; b: Thing; name: string | null; alike: number }
/** Two items that may be one: the share of their wording and of their summaries in common (0–1). */
export interface ItemPair { a: Item; b: Item; text: number; summary: number }
/** An admin's merge of two things that stands: `kept` is gone too if it was erased since. */
export interface ThingMerge { id: string; kept: Thing | null; gone: { name: string; category: string }; at: string }
export interface Duplicates { things: ThingPair[]; items: ItemPair[]; merged: ThingMerge[] }

export const duplicates = () => call<Duplicates>("/duplicates");
export interface AdminCounts {
  review: number;
  duplicates: number | null;
  duplicates_stale: boolean;
}
export const adminCounts = () => call<AdminCounts>("/admin/counts");
/** `keep` stays; `other` goes, and its names, codes and connections move to `keep`. */
export const mergeThings = (keep: string, other: string) =>
  call<{ merge: string }>(`/things/${keep}/merge`, { method: "POST", body: { other } });

/** Links in the order given, those stating one quote together, so the quote shows once. */
export function byQuote<L extends { id: string; quote: string }>(links: L[]): { quote: string; links: L[] }[] {
  const groups = new Map<string, { quote: string; links: L[] }>();
  for (const l of links) {
    const key = l.quote.trim() || `#${l.id}`; // no quote: nothing to share
    const group = groups.get(key) ?? { quote: l.quote, links: [] };
    group.links.push(l);
    groups.set(key, group);
  }
  return [...groups.values()];
}

/** What a person sees for each state, in plain words. */
export const STATE_LABEL: Record<ItemState, string> = {
  processing: "Being read",
  private: "Only you",
  pending: "Waiting for review",
  returned: "Returned to you",
  org: "In the organisation",
  failed: "Could not be read",
  retired: "Retired",
  deleted: "Deleted",
};

/** The best name an item has before (or without) a title. */
export function itemName(item: Item): string {
  if (item.title) return item.title;
  if (item.file) return item.file.split("/").pop() ?? item.file;
  if (item.url) return item.url;
  if (item.text) return item.text.length > 80 ? `${item.text.slice(0, 80)}…` : item.text;
  return "Untitled";
}

export function when(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
}
