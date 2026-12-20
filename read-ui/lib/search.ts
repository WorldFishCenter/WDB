/**
 * The Library's lists and Search everywhere (`/library`, `/items`, `/search` on `wdb_api`). The
 * server searches, filters, sorts and pages, and only ever over what the reader may see.
 */

import { cachedQuery, call } from "./coreClient";
import type { ItemType, Row, Thing } from "./items";
import type { Since } from "./review";

export type Sort = "newest" | "oldest" | "connected";
export const SORT_LABEL: Record<Sort, string> = { newest: "Newest", oldest: "Oldest", connected: "Most connected" };
export const PAGE_SIZE = 25;

/** A list's search, filters, order and page, as `wdb_api.items.Browse`. */
export interface Browse {
  q: string;
  type: ItemType | "";
  place: string; // a thing's id
  owner: string;
  since: Since;
  sort: Sort;
  offset: number;
}
export const BROWSE: Browse = { q: "", type: "", place: "", owner: "", since: "any", sort: "newest", offset: 0 };

export interface Choice {
  value: string;
  label: string;
  n: number;
}

/** A row of a list: the item, the places it names and how many things it names. */
export type Listed = Row & { places: string[]; connections: number };

export interface Listing {
  items: Listed[];
  total: number;
  facets: { types: Choice[]; places: Choice[]; owners: Choice[] };
}

/** The query string for `b`, leaving out what is the server's default. */
export function query(b: Partial<Browse>): string {
  const p = new URLSearchParams({ limit: String(PAGE_SIZE) });
  for (const [k, v] of Object.entries(b))
    if (v !== "" && v !== undefined && v !== BROWSE[k as keyof Browse]) p.set(k, String(v).trim());
  return p.toString();
}

export const libraryQuery = (b: Partial<Browse>) => cachedQuery<Listing>(`/library?${query(b)}`, "items");
export const library = (b: Partial<Browse>) => libraryQuery(b).fetch();
/** The reader's own items, in every state they may open. */
export const myItemsQuery = (b: Partial<Browse> = {}) => cachedQuery<Listing>(`/items?${query(b)}`, "items");
export const myItems = (b: Partial<Browse> = {}) => myItemsQuery(b).fetch();

export interface Found {
  items: Row[];
  total_items: number;
  things: Thing[];
  conversations: { id: string; title: string; created: string }[];
}
export const searchAll = (q: string) => call<Found>(`/search?q=${encodeURIComponent(q)}`, { tag: "items" });

export type Group = "Items" | "Things" | "Conversations";

/** One result to open: where it goes, and what is said of it. */
export interface Hit {
  key: string;
  group: Group;
  label: string;
  detail: string;
  href: string;
}

/**
 * Every result in the order the keyboard moves through them: items (then "see all" in the Library,
 * when there are more), things on the Map, the reader's conversations.
 */
export function hits(f: Found, q: string, name: (r: Row) => string): Hit[] {
  const out: Hit[] = f.items.map((r) => ({
    key: `i:${r.id}`, group: "Items", label: name(r), detail: r.type ?? "", href: `/items/${r.id}`,
  }));
  if (f.total_items > f.items.length)
    out.push({
      key: "all", group: "Items", label: `See all ${f.total_items} items in the Library`, detail: "",
      href: `/library?q=${encodeURIComponent(q.trim())}`,
    });
  for (const t of f.things)
    out.push({ key: `t:${t.id}`, group: "Things", label: t.name, detail: t.category, href: `/map?thing=${encodeURIComponent(t.id)}` });
  for (const c of f.conversations)
    out.push({ key: `c:${c.id}`, group: "Conversations", label: c.title || "Untitled conversation", detail: "", href: `/c/${c.id}` });
  return out;
}

/** The next active result, going round at either end; -1 when there is none. */
export const step = (at: number, by: 1 | -1, n: number) => (n ? (at + by + n) % n : -1);
