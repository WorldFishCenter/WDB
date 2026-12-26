/**
 * Typed client for adding and reviewing on the new core (`wdb_api.items`), through the same-origin
 * `/api/core/*` proxy. The server decides who may see and do what; `can` on an item page says so.
 */

import { BASE, cachedQuery, call, uploadToStorage, type UploadSteps } from "./coreClient";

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
  merges: boolean; // see its merge log (admin)
  upload: boolean; // say its file is uploaded (owner, while it waits to be read)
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

export { BASE };

/** Where an item's original opens: a link's source, else its file, which the API saves under its own name. */
export const originalHref = (item: Pick<Item, "id" | "url">) => item.url || `${BASE}/items/${item.id}/original`;

/** Add something; returns the item to open (an existing one when the user already has this content). */
export async function addItem(input: AddInput): Promise<{ item: Item; new: boolean }> {
  if (input.kind === "file") return addFile(input.file, input.share);
  const { kind, share } = input;
  const body = kind === "link" ? { kind, share, url: input.url } : { kind, share, text: input.text };
  return call("/items", { method: "POST", body, invalidates: ["items", "admin"] });
}

type AddSession = { item: Item; new: boolean; upload_url: string | null };
type VersionSession = { file: string; upload_url: string | null };

/**
 * Progress of adding a file. A retry passes `steps` back and resumes cleanly without creating a
 * duplicate session or re-sending already uploaded bytes.
 */
export type FileSteps = UploadSteps<AddSession>;
export type VersionSteps = UploadSteps<VersionSession>;

export async function addFile(file: File, share: boolean, steps: FileSteps = {}): Promise<{ item: Item; new: boolean }> {
  return uploadToStorage<AddSession, { item: Item; new: boolean }>(
    file,
    {
      start: (meta) => call<AddSession>("/items", { method: "POST", body: { kind: "file", share, ...meta }, invalidates: ["items", "admin"] }),
      finish: async (session) => {
        if (session.upload_url) {
          await call(`/items/${session.item.id}/uploaded`, { method: "POST", invalidates: ["items", "admin"] });
        }
        return { item: session.item, new: session.new };
      },
    },
    steps,
  );
}

/**
 * Upload a new version of an item's file: it becomes current once uploaded and WDB reads it again.
 * Passing `steps` back on retry resumes cleanly without re-sending already uploaded bytes.
 */
export async function uploadVersion(id: string, file: File, steps: VersionSteps = {}): Promise<{ item: Item }> {
  return uploadToStorage<VersionSession, { item: Item }>(
    file,
    {
      start: (meta) => call<VersionSession>(`/items/${id}/versions`, { method: "POST", body: meta, invalidates: ["items", "admin"] }),
      finish: (session, hash) =>
        call<{ item: Item }>(`/items/${id}/versions/uploaded`, {
          method: "POST",
          body: { file: session.file, hash },
          invalidates: ["items", "admin"],
        }),
    },
    steps,
  );
}

export const itemPageQuery = (id: string) => cachedQuery<ItemPage>(`/items/${id}`, "items");
export const itemPage = (id: string) => itemPageQuery(id).fetch();
export const editItem = (id: string, fields: Partial<Pick<Item, "title" | "summary" | "grain" | "type">>) =>
  call<{ item: Item }>(`/items/${id}`, { method: "PATCH", body: fields, invalidates: ["items", "admin"] });
export const moveItem = (id: string, action: "share" | "approve" | "return" | "retry" | "delete" | "restore", note?: string) =>
  call<{ item: Item }>(`/items/${id}/${action}`, { method: "POST", body: { note: note ?? null }, invalidates: ["items", "admin"] });
export const removeLink = (id: string, linkId: string) =>
  call(`/items/${id}/links/${linkId}`, { method: "DELETE", invalidates: ["items", "admin"] });
/** Undo a removal: the link comes back as it was. */
export const restoreLink = (id: string, linkId: string) =>
  call(`/items/${id}/links/${linkId}/restore`, { method: "POST", invalidates: ["items", "admin"] });
export const linkableThings = (id: string, q: string) =>
  call<Thing[]>(`/items/${id}/things?q=${encodeURIComponent(q)}`, { tag: "items" });
export const addLink = (id: string, link: CuratedInput) =>
  call(`/items/${id}/links`, { method: "POST", body: link, invalidates: ["items", "admin"] });
export const editLink = (id: string, linkId: string, link: CuratedInput) =>
  call(`/items/${id}/links/${linkId}`, { method: "PATCH", body: link, invalidates: ["items", "admin"] });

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
