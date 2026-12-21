/**
 * Pure graph layout, cluster contour, radial ego layout, and shortest-path helpers
 * for the Sigma.js Map canvas. Kept DOM- and WebGL-free for fast Node unit testing.
 */

import { UndirectedGraph } from "graphology";
import forceAtlas2 from "graphology-layout-forceatlas2";
import noverlap from "graphology-layout-noverlap";
import { bidirectional } from "graphology-shortest-path";
import { CATEGORY_COLOR, type Category, type MapData, type MapLink, type MapModel } from "./mapData";

export type MapFocus =
  | { thing: string; ego?: boolean }
  | { cluster: number }
  | { item: string }
  | { edge: string }
  | { path: { from: string; to: string | null } }
  | null;

export interface Point {
  x: number;
  y: number;
}

export interface MapNodeAttrs {
  x: number;
  y: number;
  size: number;
  color: string;
  label: string;
  fullLabel: string;
  category: Category;
  cluster: number | null;
  items: number;
  isolated: boolean;
  major: boolean;
}

export interface MapPair {
  key: string;
  source: string;
  target: string;
  links: MapLink[];
  inferred: boolean;
  crossCluster: boolean;
  relationLabel: string;
}

export interface MapEdgeAttrs {
  key: string;
  size: number;
  inferred: boolean;
  crossCluster: boolean;
  label: string;
  linkCount: number;
}

export interface ClusterRegion {
  id: number | "small";
  name: string;
  clusterId: number | null;
  thingIds: string[];
  thingCount: number;
  itemCount: number;
  thin: boolean;
  /** World-space bounding box of the island (already padded around node radii). */
  bounds: { minX: number; maxX: number; minY: number; maxY: number };
}

export interface BuiltMapGraph {
  graph: UndirectedGraph<MapNodeAttrs, MapEdgeAttrs>;
  pairs: Map<string, MapPair>;
  regions: ClusterRegion[];
  basePositions: Record<string, Point>;
}

export interface EgoLayout {
  center: string;
  positions: Record<string, Point>;
  nodes: Set<string>;
  ring1: Set<string>;
  ring2: Set<string>;
  ring1Radius: number;
  ring2Radius: number;
}

export interface PathResult {
  nodeIds: string[];
  edgeKeys: string[];
  steps: { from: string; to: string; pair: MapPair }[];
}

const GOLDEN_ANGLE = Math.PI * (3 - Math.sqrt(5));
const REGION_MIN_THINGS = 3;
const MAX_CANVAS_LABEL = 34;

export function shortLabel(name: string, max = MAX_CANVAS_LABEL): string {
  const clean = name.trim();
  if (clean.length <= max) return clean;
  return `${clean.slice(0, max - 1).trimEnd()}…`;
}

function nodeRadius(itemCount: number): number {
  return Math.min(18, Math.max(5.5, 4.8 + 2.6 * Math.sqrt(Math.max(0, itemCount))));
}

/**
 * Order major clusters so bridged clusters sit adjacent in the packing order.
 */
function orderClustersByBridges(model: MapModel, clusterIds: number[]): number[] {
  if (clusterIds.length <= 2) return clusterIds;

  const allowed = new Set(clusterIds);
  const bridgeWeight = new Map<string, number>();
  const addW = (a: number, b: number) => {
    const k = a < b ? `${a}|${b}` : `${b}|${a}`;
    bridgeWeight.set(k, (bridgeWeight.get(k) || 0) + 1);
  };
  for (const [id, own] of model.clusterOf) {
    if (!allowed.has(own)) continue;
    for (const nb of model.neighbours.get(id) || []) {
      const other = model.clusterOf.get(nb);
      if (other !== undefined && other !== own && allowed.has(other)) addW(own, other);
    }
  }
  const weight = (a: number, b: number) => bridgeWeight.get(a < b ? `${a}|${b}` : `${b}|${a}`) || 0;

  const remaining = new Set<number>(clusterIds);
  const ordered: number[] = [clusterIds[0]];
  remaining.delete(clusterIds[0]);

  while (remaining.size > 0) {
    const prev = ordered[ordered.length - 1];
    let best = -1;
    let bestScore = -1;
    for (const candidate of remaining) {
      const score = weight(prev, candidate);
      if (score > bestScore || (score === bestScore && candidate < best)) {
        best = candidate;
        bestScore = score;
      }
    }
    ordered.push(best);
    remaining.delete(best);
  }
  return ordered;
}

interface IslandDraft {
  id: number | "small";
  name: string;
  clusterId: number | null;
  thingIds: string[];
  itemCount: number;
  thin: boolean;
  local: Record<string, Point>;
  w: number;
  h: number;
  pad: number;
}

/** Lay out a single major cluster cleanly on its own local coordinates using ForceAtlas2 + Noverlap. */
function layoutMajorCluster(
  clusterId: number,
  model: MapModel,
  pairs: Map<string, MapPair>,
): IslandDraft {
  const cluster = model.clusters[clusterId];
  const sub = new UndirectedGraph<{ x: number; y: number; size: number }>();

  // Deterministic phyllotaxis initial placement, highest-mention hub near the center.
  const ranked = [...cluster.things].sort(
    (a, b) =>
      model.byId.get(b)!.items.length - model.byId.get(a)!.items.length ||
      model.byId.get(a)!.name.localeCompare(model.byId.get(b)!.name),
  );
  ranked.forEach((id, i) => {
    const r = i === 0 ? 0 : 18 * Math.sqrt(i);
    const a = i * GOLDEN_ANGLE;
    const t = model.byId.get(id)!;
    sub.addNode(id, { x: Math.cos(a) * r, y: Math.sin(a) * r, size: nodeRadius(t.items.length) });
  });

  const inCluster = new Set(cluster.things);
  for (const p of pairs.values()) {
    if (inCluster.has(p.source) && inCluster.has(p.target) && !sub.hasEdge(p.source, p.target)) {
      sub.addEdge(p.source, p.target, { weight: Math.min(4, p.links.length) });
    }
  }

  if (sub.order >= 2) {
    if (sub.size > 0) {
      forceAtlas2.assign(sub, {
        iterations: sub.order > 150 ? 120 : 160,
        getEdgeWeight: "weight",
        settings: {
          linLogMode: false,
          outboundAttractionDistribution: true,
          adjustSizes: true,
          edgeWeightInfluence: 1,
          scalingRatio: sub.order > 60 ? 16 : 11,
          strongGravityMode: false,
          gravity: 1.4,
          slowDown: 2,
          barnesHutOptimize: sub.order > 100,
          barnesHutTheta: 0.5,
        },
      });
    }
    noverlap.assign(sub, {
      maxIterations: 80,
      settings: { margin: 14, ratio: 1.4, speed: 3 },
    });
  }

  let minX = Infinity;
  let maxX = -Infinity;
  let minY = Infinity;
  let maxY = -Infinity;
  const local: Record<string, Point> = {};
  sub.forEachNode((id, attrs) => {
    local[id] = { x: attrs.x, y: attrs.y };
    if (attrs.x < minX) minX = attrs.x;
    if (attrs.x > maxX) maxX = attrs.x;
    if (attrs.y < minY) minY = attrs.y;
    if (attrs.y > maxY) maxY = attrs.y;
  });

  // Normalize so island's nodes sit centered around (0, 0), and give narrow islands enough width
  // so their header titles read cleanly without cramped ellipsis.
  const pad = Math.max(26, Math.min(42, 22 + Math.sqrt(cluster.things.length) * 2.2));
  const rawW = Math.max(40, maxX - minX);
  const rawH = Math.max(40, maxY - minY);
  const titleMinW = Math.min(240, Math.max(136, cluster.name.length * 7.5 + 48));
  const cx = (minX + maxX) / 2;
  const cy = (minY + maxY) / 2;
  for (const id of Object.keys(local)) {
    local[id] = { x: local[id].x - cx, y: local[id].y - cy };
  }

  return {
    id: clusterId,
    name: cluster.name,
    clusterId,
    thingIds: cluster.things,
    itemCount: cluster.items.length,
    thin: cluster.thin,
    local,
    w: Math.max(rawW + pad * 2, titleMinW),
    h: Math.max(rawH + pad * 2, 110),
    pad,
  };
}

/** Group tiny 2-node clusters into one tidy island so they never float around the perimeter. */
function layoutSmallClusters(smallClusterIds: number[], model: MapModel): IslandDraft {
  const groups = smallClusterIds.map((cid) => model.clusters[cid]);
  const cols = Math.max(3, Math.ceil(Math.sqrt(groups.length * 1.4)));
  const cellW = 78;
  const cellH = 44;
  const rows = Math.ceil(groups.length / cols);

  const local: Record<string, Point> = {};
  const thingIds: string[] = [];
  const itemSet = new Set<string>();

  groups.forEach((c, idx) => {
    const col = idx % cols;
    const row = Math.floor(idx / cols);
    const gx = (col - (cols - 1) / 2) * cellW;
    const gy = ((rows - 1) / 2 - row) * cellH;
    c.items.forEach((it) => itemSet.add(it));
    c.things.forEach((id, j) => {
      thingIds.push(id);
      const offset = c.things.length === 1 ? 0 : (j - (c.things.length - 1) / 2) * 30;
      local[id] = { x: gx + offset, y: gy };
    });
  });

  const pad = 28;
  return {
    id: "small",
    name: `Small clusters (${groups.length})`,
    clusterId: null,
    thingIds,
    itemCount: itemSet.size,
    thin: groups.every((g) => g.thin),
    local,
    w: Math.max(120, (cols - 1) * cellW + 40) + pad * 2,
    h: Math.max(60, (rows - 1) * cellH + 24) + pad * 2,
    pad,
  };
}

const builtCache = new WeakMap<MapModel, BuiltMapGraph>();

/**
 * Build a Graphology graph with distinctive, non-overlapping organic cluster islands,
 * soft cluster contours, and a tidy peripheral band for unlinked things.
 */
export function buildMapGraph(model: MapModel, data: MapData): BuiltMapGraph {
  const cached = builtCache.get(model);
  if (cached) return cached;

  const graph = new UndirectedGraph<MapNodeAttrs, MapEdgeAttrs>();
  const pairs = new Map<string, MapPair>();

  // Prominent hub labels: each cluster's lead plus the top 24 most-mentioned things.
  const majorIds = new Set(
    [...model.byId.values()]
      .sort((a, b) => b.items.length - a.items.length || a.name.localeCompare(b.name))
      .slice(0, 24)
      .map((t) => t.id),
  );
  model.clusters.forEach((c) => majorIds.add(c.lead));

  // Build deduplicated undirected pairs with relation summaries.
  for (const l of data.links) {
    if (l.subject === l.object || !model.byId.has(l.subject) || !model.byId.has(l.object)) continue;
    const [source, target] = l.subject < l.object ? [l.subject, l.object] : [l.object, l.subject];
    const key = `${source}|${target}`;
    const existing = pairs.get(key);
    if (existing) {
      existing.links.push(l);
      existing.inferred &&= l.basis === "inferred";
    } else {
      const cs = model.clusterOf.get(source);
      const ct = model.clusterOf.get(target);
      pairs.set(key, {
        key,
        source,
        target,
        links: [l],
        inferred: l.basis === "inferred",
        crossCluster: cs !== undefined && ct !== undefined && cs !== ct,
        relationLabel: l.relation,
      });
    }
  }
  for (const p of pairs.values()) {
    const distinct = [...new Set(p.links.map((l) => l.relation).filter(Boolean))];
    p.relationLabel = distinct.length <= 1 ? (distinct[0] || "") : `${distinct[0]} (+${distinct.length - 1})`;
  }

  // Split clusters into major (>= 3 things) and small (< 3 things).
  const majorClusterIds = model.clusters.filter((c) => c.things.length >= REGION_MIN_THINGS).map((c) => c.id);
  const smallClusterIds = model.clusters.filter((c) => c.things.length < REGION_MIN_THINGS).map((c) => c.id);
  const orderedMajor = orderClustersByBridges(model, majorClusterIds);

  const islands: IslandDraft[] = orderedMajor.map((cid) => layoutMajorCluster(cid, model, pairs));
  if (smallClusterIds.length > 0) {
    islands.push(layoutSmallClusters(smallClusterIds, model));
  }

  // Pack islands cleanly into non-overlapping, top-aligned rows with generous header breathing room.
  const totalArea = islands.reduce((s, isl) => s + isl.w * isl.h, 0);
  const gapX = 76;
  const gapY = 104; // clean vertical space for Figma-style frame headers above the next row
  const targetWidth = Math.max(
    islands.reduce((m, isl) => Math.max(m, isl.w), 0),
    Math.sqrt(Math.max(1, totalArea)) * 1.5,
  );

  // Build rows top-to-bottom (in Sigma world coordinates, positive Y goes UP).
  const rows: { items: IslandDraft[]; width: number; height: number }[] = [];
  let curRow: IslandDraft[] = [];
  let curW = 0;
  let curH = 0;

  for (const isl of islands) {
    const nextW = curRow.length === 0 ? isl.w : curW + gapX + isl.w;
    if (curRow.length > 0 && nextW > targetWidth) {
      rows.push({ items: curRow, width: curW, height: curH });
      curRow = [isl];
      curW = isl.w;
      curH = isl.h;
    } else {
      curRow.push(isl);
      curW = nextW;
      curH = Math.max(curH, isl.h);
    }
  }
  if (curRow.length > 0) rows.push({ items: curRow, width: curW, height: curH });

  const regions: ClusterRegion[] = [];
  const basePositions: Record<string, Point> = {};

  let cursorY = 0; // top edge of current row (goes downward: negative Y in Sigma)
  let globalMinX = Infinity;
  let globalMaxX = -Infinity;
  let globalMinY = Infinity;
  let globalMaxY = -Infinity;

  for (const row of rows) {
    // Center each row horizontally around x = 0, and top-align every frame in the row cleanly.
    let cursorX = -row.width / 2;

    for (const isl of row.items) {
      const centerX = cursorX + isl.w / 2;
      const centerY = cursorY - isl.h / 2;

      for (const id of isl.thingIds) {
        const lp = isl.local[id];
        const x = centerX + lp.x;
        const y = centerY + lp.y;
        basePositions[id] = { x, y };

        const t = model.byId.get(id)!;
        graph.addNode(id, {
          x,
          y,
          size: nodeRadius(t.items.length),
          color: CATEGORY_COLOR[t.category],
          label: shortLabel(t.name),
          fullLabel: t.name,
          category: t.category,
          cluster: model.clusterOf.get(id) ?? null,
          items: t.items.length,
          isolated: false,
          major: majorIds.has(id),
        });
      }

      const bounds = {
        minX: cursorX,
        maxX: cursorX + isl.w,
        minY: cursorY - isl.h,
        maxY: cursorY,
      };
      if (bounds.minX < globalMinX) globalMinX = bounds.minX;
      if (bounds.maxX > globalMaxX) globalMaxX = bounds.maxX;
      if (bounds.minY < globalMinY) globalMinY = bounds.minY;
      if (bounds.maxY > globalMaxY) globalMaxY = bounds.maxY;

      regions.push({
        id: isl.id,
        name: isl.name,
        clusterId: isl.clusterId,
        thingIds: isl.thingIds,
        thingCount: isl.thingIds.length,
        itemCount: isl.itemCount,
        thin: isl.thin,
        bounds,
      });

      cursorX += isl.w + gapX;
    }
    cursorY -= row.height + gapY;
  }

  for (const p of pairs.values()) {
    if (!graph.hasNode(p.source) || !graph.hasNode(p.target)) continue;
    graph.addEdgeWithKey(p.key, p.source, p.target, {
      key: p.key,
      size: Math.min(2.2, 1 + 0.25 * Math.log2(p.links.length + 1)),
      inferred: p.inferred,
      crossCluster: p.crossCluster,
      label: p.relationLabel,
      linkCount: p.links.length,
    });
  }

  // Place isolated ("not linked") things in a neat band below the cluster islands.
  if (model.isolated.length > 0) {
    const sortedIso = [...model.isolated].sort((a, b) => {
      const ta = model.byId.get(a)!;
      const tb = model.byId.get(b)!;
      return ta.category.localeCompare(tb.category) || ta.name.localeCompare(tb.name);
    });
    const hasConnected = Number.isFinite(globalMinX);
    const spanX = hasConnected ? Math.max(320, globalMaxX - globalMinX) : 360;
    const cols = Math.max(8, Math.round(Math.sqrt(sortedIso.length * 3.5)));
    const step = Math.max(32, Math.min(54, spanX / Math.max(cols, 10)));
    const bandWidth = (Math.min(cols, sortedIso.length) - 1) * step;
    const startX = hasConnected ? (globalMinX + globalMaxX) / 2 - bandWidth / 2 : -bandWidth / 2;
    const startY = hasConnected ? globalMinY - 96 : 0;

    sortedIso.forEach((id, i) => {
      const t = model.byId.get(id)!;
      const col = i % cols;
      const row = Math.floor(i / cols);
      const x = startX + col * step;
      const y = startY - row * step;
      basePositions[id] = { x, y };
      graph.addNode(id, {
        x,
        y,
        size: nodeRadius(t.items.length),
        color: CATEGORY_COLOR[t.category],
        label: shortLabel(t.name),
        fullLabel: t.name,
        category: t.category,
        cluster: null,
        items: t.items.length,
        isolated: true,
        major: false,
      });
    });
  }

  const built: BuiltMapGraph = { graph, pairs, regions, basePositions };
  builtCache.set(model, built);
  return built;
}

/**
 * Compute a clean concentric radial ("Ego") layout centered on `centerId`.
 * Direct neighbours sit on ring 1; 2-step neighbours sit on ring 2 near the ring-1 node that joins them.
 */
export function computeEgoLayout(
  model: MapModel,
  centerId: string,
  depth: 1 | 2,
  hidden: Set<Category> = new Set(),
): EgoLayout {
  const visible = (id: string) => {
    const t = model.byId.get(id);
    return Boolean(t && !hidden.has(t.category));
  };

  const positions: Record<string, Point> = { [centerId]: { x: 0, y: 0 } };
  const ring1List = [...(model.neighbours.get(centerId) || [])]
    .filter((id) => id !== centerId && visible(id))
    .sort((a, b) => {
      const ta = model.byId.get(a)!;
      const tb = model.byId.get(b)!;
      return (
        ta.category.localeCompare(tb.category) ||
        tb.items.length - ta.items.length ||
        ta.name.localeCompare(tb.name)
      );
    });

  const ring1 = new Set(ring1List);
  const ring1Radius = Math.max(130, ring1List.length * 14);
  const angleOf = new Map<string, number>();

  ring1List.forEach((id, idx) => {
    const angle = Math.PI / 2 - (2 * Math.PI * idx) / Math.max(1, ring1List.length);
    angleOf.set(id, angle);
    positions[id] = { x: Math.cos(angle) * ring1Radius, y: Math.sin(angle) * ring1Radius };
  });

  const ring2 = new Set<string>();
  const ring2Parent = new Map<string, string>();
  if (depth === 2) {
    for (const r1 of ring1List) {
      for (const nb of model.neighbours.get(r1) || []) {
        if (nb === centerId || ring1.has(nb) || ring2.has(nb) || !visible(nb)) continue;
        ring2.add(nb);
        ring2Parent.set(nb, r1);
      }
    }
  }

  const ring2List = [...ring2].sort((a, b) => {
    const pa = angleOf.get(ring2Parent.get(a)!) ?? 0;
    const pb = angleOf.get(ring2Parent.get(b)!) ?? 0;
    return pb - pa || model.byId.get(a)!.name.localeCompare(model.byId.get(b)!.name);
  });

  const ring2Radius = ring2List.length ? Math.max(ring1Radius + 140, ring2List.length * 10) : ring1Radius;
  ring2List.forEach((id, idx) => {
    const angle = Math.PI / 2 - (2 * Math.PI * idx) / Math.max(1, ring2List.length);
    positions[id] = { x: Math.cos(angle) * ring2Radius, y: Math.sin(angle) * ring2Radius };
  });

  const nodes = new Set<string>([centerId, ...ring1, ...ring2]);
  return { center: centerId, positions, nodes, ring1, ring2, ring1Radius, ring2Radius };
}

/** Find the shortest undirected path between two visible things on the map. */
export function findShortestPath(
  built: BuiltMapGraph,
  fromId: string,
  toId: string,
  hidden: Set<Category> = new Set(),
): PathResult | null {
  if (!fromId || !toId || fromId === toId) return null;
  if (!built.graph.hasNode(fromId) || !built.graph.hasNode(toId)) return null;

  let nodeIds: string[] | null = null;
  if (hidden.size === 0) {
    nodeIds = bidirectional(built.graph, fromId, toId);
  } else {
    const visible = (id: string) => !hidden.has(built.graph.getNodeAttribute(id, "category"));
    if (!visible(fromId) || !visible(toId)) return null;
    const prev = new Map<string, string | null>([[fromId, null]]);
    const queue: string[] = [fromId];
    for (let head = 0; head < queue.length; head++) {
      const cur = queue[head];
      if (cur === toId) break;
      built.graph.forEachNeighbor(cur, (nb) => {
        if (!prev.has(nb) && visible(nb)) {
          prev.set(nb, cur);
          queue.push(nb);
        }
      });
    }
    if (prev.has(toId)) {
      const chain: string[] = [];
      let cur: string | null = toId;
      while (cur !== null) {
        chain.push(cur);
        cur = prev.get(cur) ?? null;
      }
      nodeIds = chain.reverse();
    }
  }

  if (!nodeIds || nodeIds.length < 2) return null;

  const edgeKeys: string[] = [];
  const steps: { from: string; to: string; pair: MapPair }[] = [];
  for (let i = 0; i < nodeIds.length - 1; i++) {
    const a = nodeIds[i];
    const b = nodeIds[i + 1];
    const key = a < b ? `${a}|${b}` : `${b}|${a}`;
    const pair = built.pairs.get(key);
    if (!pair) return null;
    edgeKeys.push(key);
    steps.push({ from: a, to: b, pair });
  }
  return { nodeIds, edgeKeys, steps };
}
