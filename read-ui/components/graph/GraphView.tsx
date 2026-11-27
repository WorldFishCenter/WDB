"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import cytoscape, { type Core, type ElementDefinition } from "cytoscape";
import type { Association } from "@/lib/contract";
import {
  communityName,
  edgeKey,
  edgesForFocusedNode,
  neighboursOf,
  prettifyId,
  subgraphFromAssociations,
} from "@/lib/graphData";
import { useGraphData } from "@/lib/graphStore";
import { useSourceViewer } from "../source/SourceViewerProvider";
import { useExploration, type GraphBridge } from "@/lib/exploration";
import { Icon } from "../Icon";
import { ensureFcose, fcoseOptions, SUBGRAPH_CY_STYLE } from "./cyConfig";
import styles from "./graph.module.scss";

ensureFcose();

interface SelectedNode {
  id: string;
  label: string;
  fileType?: string;
  community: number;
  sourceFile?: string;
  degree: number;
  expandable: number;
}

export function GraphView({ associations }: { associations: Association[] }) {
  const containerRef = useRef<HTMLDivElement>(null);
  const cyRef = useRef<Core | null>(null);
  const { graph, nodeMeta } = useGraphData();
  const { openSource } = useSourceViewer();
  const { focusEntity, reframeTo, clearReframe, registerGraph } = useExploration();
  const [selected, setSelected] = useState<SelectedNode | null>(null);

  const reframeRef = useRef(reframeTo);
  reframeRef.current = reframeTo;
  const clearReframeRef = useRef(clearReframe);
  clearReframeRef.current = clearReframe;

  const shownNodes = useRef<Set<string>>(new Set());
  const shownEdges = useRef<Set<string>>(new Set());

  const seed = useMemo(() => subgraphFromAssociations(associations), [associations]);

  const graphRef = useRef(graph);
  graphRef.current = graph;
  const nodeMetaRef = useRef(nodeMeta);
  nodeMetaRef.current = nodeMeta;
  const focusEntityRef = useRef(focusEntity);
  focusEntityRef.current = focusEntity;

  const labelFor = (id: string) => nodeMetaRef.current.get(id)?.label || prettifyId(id);

  // ---- init Cytoscape once -------------------------------------------------
  useEffect(() => {
    if (!containerRef.current || cyRef.current) return;
    const cy = cytoscape({
      container: containerRef.current,
      style: SUBGRAPH_CY_STYLE,
      minZoom: 0.2,
      maxZoom: 2.5,
    });
    cyRef.current = cy;
    if (process.env.NODE_ENV !== "production") {
      (window as Window & { __cy?: Core }).__cy = cy;
    }

    cy.on("tap", "node", (evt) => reframeRef.current(evt.target.id()));
    cy.on("tap", (evt) => {
      if (evt.target === cy) clearReframeRef.current();
    });
    cy.on("mouseover", "node", (evt) => evt.target.closedNeighborhood().addClass("showlabel"));
    cy.on("mouseout", "node", (evt) => evt.target.closedNeighborhood().removeClass("showlabel"));

    return () => {
      cy.destroy();
      cyRef.current = null;
    };
  }, []);

  // ---- (re)build the subgraph when the answer changes ----------------------
  useEffect(() => {
    const cy = cyRef.current;
    if (!cy) return;

    const degree: Record<string, number> = {};
    seed.edges.forEach((e) => {
      degree[e.source] = (degree[e.source] || 0) + 1;
      degree[e.target] = (degree[e.target] || 0) + 1;
    });

    const els: ElementDefinition[] = [];
    shownNodes.current = new Set();
    shownEdges.current = new Set();

    const labelAll = seed.nodeIds.size <= 14;
    seed.nodeIds.forEach((id) => {
      shownNodes.current.add(id);
      const major = labelAll || (degree[id] || 0) >= 3;
      els.push({
        data: { id, label: labelFor(id), deg: Math.min(degree[id] || 1, 10) },
        classes: major ? "seed lbl" : "seed",
      });
    });
    seed.edges.forEach((e) => {
      shownEdges.current.add(edgeKey(e.source, e.target, e.relation));
      els.push({
        data: {
          id: e.id,
          source: e.source,
          target: e.target,
          relation: e.relation,
          confidence: e.confidence,
        },
      });
    });

    cy.batch(() => {
      cy.elements().remove();
      cy.add(els);
    });
    runLayout(false);
    // Preserve active focus when nodeMeta resolves asynchronously after mount.
    if (focusEntityRef.current) applyFocus(focusEntityRef.current);
    else clearVisual();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [seed, nodeMeta]);

  // ---- selection driven by shared focusEntity ------------------------------
  useEffect(() => {
    if (!cyRef.current) return;
    if (focusEntity) applyFocus(focusEntity);
    else clearVisual();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [focusEntity]);

  // ---- register hover-pulse bridge for AnswerPane --------------------------
  useEffect(() => {
    const bridge: GraphBridge = {
      highlight: (ids) => {
        const cy = cyRef.current;
        if (!cy) return;
        cy.batch(() => {
          cy.nodes().removeClass("pulse");
          ids.forEach((id) => {
            const n = cy.getElementById(id);
            if (!n.empty()) n.addClass("pulse");
          });
        });
      },
      clearHighlight: () => cyRef.current?.nodes().removeClass("pulse"),
    };
    registerGraph(bridge);
    return () => registerGraph(null);
  }, [registerGraph]);

  // ---- keep canvas sized to container --------------------------------------
  useEffect(() => {
    const el = containerRef.current;
    const cy = cyRef.current;
    if (!el || !cy) return;
    const ro = new ResizeObserver(() => cy.resize());
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  function runLayout(animate: boolean) {
    const cy = cyRef.current;
    if (!cy || cy.elements().length === 0) return;
    cy.layout(fcoseOptions("subgraph", animate)).run();
  }

  function countExpandable(id: string): number {
    return neighboursOf(id, graphRef.current, shownNodes.current, shownEdges.current).nodes.length;
  }

  function applyFocus(id: string) {
    const cy = cyRef.current;
    if (!cy) return;
    let node = cy.getElementById(id);

    // If the user clicked a neighbour in EntityView that isn't yet on the canvas, add it along
    // with any committed edges connecting it to already-shown nodes so both panes stay in sync.
    if (node.empty()) {
      const { exists, edges } = edgesForFocusedNode(id, graphRef.current, shownNodes.current, shownEdges.current);
      if (exists) {
        cy.batch(() => {
          shownNodes.current.add(id);
          cy.add({ data: { id, label: labelFor(id), deg: 2 }, classes: "context lbl" });
          edges.forEach((e) => {
            shownEdges.current.add(edgeKey(e.source, e.target, e.relation));
            cy.add({
              data: {
                id: e.id,
                source: e.source,
                target: e.target,
                relation: e.relation,
                confidence: e.confidence,
              },
            });
          });
        });
        runLayout(true);
        node = cy.getElementById(id);
      }
    }

    if (node.empty()) {
      clearVisual();
      return;
    }

    cy.elements().unselect();
    node.select();

    const connected = node.closedNeighborhood();
    cy.elements().addClass("faded");
    connected.removeClass("faded");
    node.connectedEdges().removeClass("faded").addClass("hl");

    const meta = nodeMetaRef.current.get(id);
    setSelected({
      id,
      label: labelFor(id),
      fileType: meta?.file_type,
      community: meta?.community ?? 9,
      sourceFile: meta?.source_file,
      degree: node.degree(false),
      expandable: countExpandable(id),
    });
  }

  function clearVisual() {
    const cy = cyRef.current;
    if (!cy) return;
    cy.elements().unselect().removeClass("faded").removeClass("hl");
    setSelected(null);
  }

  function expand(id: string) {
    const cy = cyRef.current;
    if (!cy) return;
    const { nodes, edges } = neighboursOf(id, graphRef.current, shownNodes.current, shownEdges.current);
    if (nodes.length === 0 && edges.length === 0) return;

    cy.batch(() => {
      nodes.forEach((nid) => {
        if (shownNodes.current.has(nid)) return;
        shownNodes.current.add(nid);
        cy.add({ data: { id: nid, label: labelFor(nid), deg: 2 }, classes: "context lbl" });
      });
      edges.forEach((e) => {
        const key = `${e.source}->${e.target}:${e.relation}`;
        if (shownEdges.current.has(key)) return;
        if (!shownNodes.current.has(e.source) || !shownNodes.current.has(e.target)) return;
        shownEdges.current.add(key);
        cy.add({
          data: {
            id: e.id,
            source: e.source,
            target: e.target,
            relation: e.relation,
            confidence: e.confidence,
          },
        });
      });
    });
    runLayout(true);
    setSelected((s) =>
      s && s.id === id
        ? { ...s, expandable: countExpandable(id), degree: cy.getElementById(id).degree(false) }
        : s,
    );
  }

  const zoomBy = (factor: number) => {
    const cy = cyRef.current;
    if (!cy) return;
    cy.zoom({ level: cy.zoom() * factor, renderedPosition: { x: cy.width() / 2, y: cy.height() / 2 } });
  };
  const fit = () => cyRef.current?.fit(undefined, 36);

  return (
    <div className={styles.graph}>
      <div ref={containerRef} className={styles.canvas} />

      <div className={styles.legend} aria-hidden>
        <div className={styles.legendRow}>
          <span className={styles.legendSwatch} /> Stated in a source
        </div>
        <div className={styles.legendRow}>
          <span className={`${styles.legendSwatch} ${styles.swatchInferred}`} /> Inferred: a lead
        </div>
      </div>

      <div className={styles.controls}>
        <button type="button" onClick={() => zoomBy(1.25)} title="Zoom in" aria-label="Zoom in">
          <Icon name="plus" size={16} />
        </button>
        <button type="button" onClick={() => zoomBy(0.8)} title="Zoom out" aria-label="Zoom out">
          <Icon name="minus" size={16} />
        </button>
        <button type="button" onClick={fit} title="Fit to view" aria-label="Fit to view">
          <Icon name="fit" size={16} />
        </button>
      </div>

      {!selected && <div className={styles.hint}>Click a node to see what the graph records about it</div>}

      {selected && (
        <div className={styles.inspector} role="region" aria-label="Selected node">
          <div className={styles.inspectorHead}>
            <span className={styles.inspectorTitle}>{selected.label}</span>
            <button type="button" className={styles.inspectorClose} onClick={() => clearReframe()}>
              Clear selection
            </button>
          </div>
          <div className={styles.inspectorMeta}>
            {selected.fileType || "concept"} · {communityName(selected.community)} · {selected.degree} links shown
          </div>
          <div className={styles.inspectorActions}>
            <button
              className={styles.action}
              onClick={() => expand(selected.id)}
              disabled={selected.expandable === 0}
              title={selected.expandable === 0 ? "All connections already shown" : "Add this node's connections"}
            >
              <Icon name="graph" size="0.95em" />
              {selected.expandable > 0 ? `Show ${selected.expandable} more neighbours` : "All neighbours shown"}
            </button>
            {selected.sourceFile && (
              <button className={`${styles.action} ${styles.actionGhost}`} onClick={() => openSource(selected.sourceFile!)}>
                <Icon name="doc" size="0.95em" />
                Open its note
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
