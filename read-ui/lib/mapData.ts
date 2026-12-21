/**
 * The Map's data (T40): what `GET /graph` sends, and what the page reads from it. Clusters are
 * found with Louvain over the links between things, each named by its main topic; a thing with no
 * link is isolated, a thing linked into another cluster is a bridge, and a cluster whose things
 * come from few items is thin.
 */

import { UndirectedGraph } from "graphology";
import louvain from "graphology-communities-louvain";
import { cachedQuery } from "./coreClient";

export const graphQuery = () => cachedQuery<MapData>("/graph", "items");
export const fetchGraph = () => graphQuery().fetch();

export type Category =
  | "person"
  | "organisation"
  | "place"
  | "project"
  | "publication"
  | "dataset"
  | "species"
  | "topic";

/** A Map-only palette (DESIGN.md, The Map Key Rule), checked for colour-blind separation. */
export const CATEGORIES: { id: Category; label: string; singular: string; color: string }[] = [
  { id: "person", label: "People", singular: "Person", color: "#d0587e" },
  { id: "organisation", label: "Organisations", singular: "Organisation", color: "#0092b8" },
  { id: "place", label: "Places", singular: "Place", color: "#d2741c" },
  { id: "project", label: "Projects", singular: "Project", color: "#2f6fd0" },
  { id: "publication", label: "Publications", singular: "Publication", color: "#6f9a2a" },
  { id: "dataset", label: "Datasets", singular: "Dataset", color: "#b8509f" },
  { id: "species", label: "Species", singular: "Species", color: "#b5862a" },
  { id: "topic", label: "Topics", singular: "Topic", color: "#7a5cc7" },
];

export const CATEGORY_COLOR = Object.fromEntries(
  CATEGORIES.map((c) => [c.id, c.color]),
) as Record<Category, string>;

export const CATEGORY_SINGULAR = Object.fromEntries(
  CATEGORIES.map((c) => [c.id, c.singular]),
) as Record<Category, string>;

export interface MapThing {
  id: string;
  category: Category;
  name: string;
  aliases: string[];
  codes: string[];
  description: string;
  visibility: "private" | "org";
  items: string[]; // the items that mention it
}

export interface MapLink {
  id: string;
  subject: string;
  relation: string;
  object: string;
  quote: string;
  basis: "extracted" | "inferred" | "curated";
  note: string;
  author_name: string;
  at: string;
  item: string;
}

export interface MapData {
  things: MapThing[];
  links: MapLink[];
  items: Record<string, { title: string; kind: "document" | "dataset" | "note" | "idea" | null }>;
}

export interface Cluster {
  id: number;
  name: string; // its main topic's name
  lead: string; // that thing
  things: string[];
  items: string[];
  thin: boolean;
}

export interface Bridge {
  thing: string;
  clusters: number[]; // the other clusters it links into
}

export interface MapModel {
  byId: Map<string, MapThing>;
  neighbours: Map<string, Set<string>>;
  linksOf: Map<string, MapLink[]>;
  clusterOf: Map<string, number>;
  clusters: Cluster[]; // largest first
  isolated: string[];
  bridges: Bridge[];
}

/** A cluster that rests on this many items or fewer is thin. */
export const THIN = 2;

// Louvain is randomised: a fixed seed keeps the same clusters from one visit to the next.
function seeded(seed: number): () => number {
  return () => {
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const byName = (m: Map<string, MapThing>) => (a: string, b: string) =>
  m.get(a)!.name.localeCompare(m.get(b)!.name);

// One analysis per reply: the Map and the Overview share it, and a page shown again reuses it.
const analysed = new WeakMap<MapData, MapModel>();

export function analyse(data: MapData): MapModel {
  const kept = analysed.get(data);
  if (kept) return kept;
  const byId = new Map(data.things.map((t) => [t.id, t]));
  const neighbours = new Map(data.things.map((t) => [t.id, new Set<string>()]));
  const linksOf = new Map(data.things.map((t) => [t.id, [] as MapLink[]]));
  const g = new UndirectedGraph();

  for (const l of data.links) {
    if (l.subject === l.object || !byId.has(l.subject) || !byId.has(l.object)) continue;
    neighbours.get(l.subject)!.add(l.object);
    neighbours.get(l.object)!.add(l.subject);
    linksOf.get(l.subject)!.push(l);
    linksOf.get(l.object)!.push(l);
    for (const n of [l.subject, l.object]) if (!g.hasNode(n)) g.addNode(n);
    if (g.hasEdge(l.subject, l.object))
      g.updateEdgeAttribute(l.subject, l.object, "weight", (w: number) => w + 1);
    else g.addEdge(l.subject, l.object, { weight: 1 });
  }

  const found = g.order ? louvain(g, { rng: seeded(40), getEdgeWeight: "weight" }) : {};
  const groups = new Map<number, string[]>();
  for (const [thing, c] of Object.entries(found)) groups.set(c, [...(groups.get(c) || []), thing]);

  const clusterOf = new Map<string, number>();
  const clusters: Cluster[] = [...groups.values()]
    .sort((a, b) => b.length - a.length || byName(byId)(a[0], b[0]))
    .map((things, id) => {
      things.sort(byName(byId));
      things.forEach((t) => clusterOf.set(t, id));
      const items = [...new Set(things.flatMap((t) => byId.get(t)!.items))].sort();
      const weight = (t: string) => byId.get(t)!.items.length * 1000 + neighbours.get(t)!.size;
      const topics = things.filter((t) => byId.get(t)!.category === "topic");
      const lead = (topics.length ? topics : things).reduce((a, b) => (weight(b) > weight(a) ? b : a));
      return { id, name: byId.get(lead)!.name, lead, things, items, thin: items.length <= THIN };
    });

  const bridges: Bridge[] = [];
  for (const [thing, own] of clusterOf) {
    const other = new Set([...neighbours.get(thing)!].map((n) => clusterOf.get(n)!).filter((c) => c !== own));
    if (other.size) bridges.push({ thing, clusters: [...other].sort((a, b) => a - b) });
  }
  bridges.sort((a, b) => b.clusters.length - a.clusters.length || byName(byId)(a.thing, b.thing));

  const isolated = data.things.filter((t) => !neighbours.get(t.id)!.size).map((t) => t.id).sort(byName(byId));
  const model = { byId, neighbours, linksOf, clusterOf, clusters, isolated, bridges };
  analysed.set(data, model);
  return model;
}

/** The things within `depth` links of `id`, itself included. */
export function neighbourhood(model: MapModel, id: string, depth: 1 | 2): Set<string> {
  const near = new Set([id, ...(model.neighbours.get(id) || [])]);
  if (depth === 2) for (const n of [...near]) model.neighbours.get(n)?.forEach((m) => near.add(m));
  return near;
}

/** Things whose name or another name contains `q`, ignoring case and accents; names first. */
export function search(model: MapModel, q: string, limit = 8): MapThing[] {
  const fold = (s: string) => s.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
  const want = fold(q.trim());
  if (!want) return [];
  const hits: [number, MapThing][] = [];
  for (const t of model.byId.values()) {
    const name = fold(t.name);
    const rank = name.startsWith(want) ? 0 : name.includes(want) ? 1 : t.aliases.some((a) => fold(a).includes(want)) ? 2 : -1;
    if (rank >= 0) hits.push([rank, t]);
  }
  return hits
    .sort((a, b) => a[0] - b[0] || b[1].items.length - a[1].items.length || a[1].name.localeCompare(b[1].name))
    .slice(0, limit)
    .map(([, t]) => t);
}

/** "1 item", "3 items". */
export const count = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
