"use client";

/**
 * Session-level graph store: fetches `/api/graph` (proxying `wdb_api`'s `GET /graph`) **once**
 * and shares the parsed `GraphJson` and `nodeMeta` map across both `AnswerView` (even across
 * repeated questions) and `GlobalGraphExplorer`.
 */

import { createContext, useContext, useEffect, useMemo, useState } from "react";
import { buildNodeMeta, type GraphJson, type NodeMeta } from "./graphData";

export interface GraphStoreValue {
  graph: GraphJson | null;
  nodeMeta: Map<string, NodeMeta>;
  graphError: string | null;
  loading: boolean;
}

const EMPTY_META = new Map<string, NodeMeta>();

const GraphStoreContext = createContext<GraphStoreValue>({
  graph: null,
  nodeMeta: EMPTY_META,
  graphError: null,
  loading: false,
});

export function GraphDataProvider({ children }: { children: React.ReactNode }) {
  const [graph, setGraph] = useState<GraphJson | null>(null);
  const [graphError, setGraphError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let alive = true;
    fetch("/api/graph")
      .then(async (r) => ({ ok: r.ok, body: await r.json().catch(() => null) }))
      .then(({ ok, body }) => {
        if (!alive) return;
        if (!ok || !body || body.error) {
          setGraphError(body?.error ?? "Could not load graphify-out/graph.json.");
          return;
        }
        if (!Array.isArray(body.nodes) || !Array.isArray(body.links)) {
          setGraphError("graphify-out/graph.json is missing nodes/links.");
          return;
        }
        setGraph(body as GraphJson);
        setGraphError(null);
      })
      .catch((e) => {
        if (alive) setGraphError(`Could not reach the graph route: ${(e as Error).message}`);
      })
      .finally(() => {
        if (alive) setLoading(false);
      });

    return () => {
      alive = false;
    };
  }, []);

  const nodeMeta = useMemo(() => buildNodeMeta(graph), [graph]);

  const value = useMemo<GraphStoreValue>(
    () => ({ graph, nodeMeta, graphError, loading }),
    [graph, nodeMeta, graphError, loading],
  );

  return <GraphStoreContext.Provider value={value}>{children}</GraphStoreContext.Provider>;
}

export function useGraphData(): GraphStoreValue {
  return useContext(GraphStoreContext);
}
