"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import cytoscape, { type Core, type ElementDefinition } from "cytoscape";
import type { Association } from "@/lib/contract";
import { subgraphFromAssociations } from "@/lib/graphData";
import { useExploration, type GraphBridge } from "@/lib/exploration";
import { Icon } from "../Icon";
import { ensureFcose, fcoseOptions, subgraphStyle, useTheme } from "./cyConfig";
import styles from "./graph.module.scss";

ensureFcose();

interface SelectedNode {
  id: string;
  degree: number;
}

/** The answer's own links as a graph: click a node to light its links. */
export function GraphView({ associations }: { associations: Association[] }) {
  const containerRef = useRef<HTMLDivElement>(null);
  const cyRef = useRef<Core | null>(null);
  const { focusEntity, reframeTo, clearReframe, registerGraph } = useExploration();
  const [selected, setSelected] = useState<SelectedNode | null>(null);

  const reframeRef = useRef(reframeTo);
  reframeRef.current = reframeTo;
  const clearReframeRef = useRef(clearReframe);
  clearReframeRef.current = clearReframe;

  const seed = useMemo(() => subgraphFromAssociations(associations), [associations]);

  const focusEntityRef = useRef(focusEntity);
  focusEntityRef.current = focusEntity;

  function runLayout(animate: boolean) {
    const cy = cyRef.current;
    if (!cy || cy.elements().length === 0) return;
    cy.layout(fcoseOptions(animate)).run();
  }

  function applyFocus(id: string) {
    const cy = cyRef.current;
    if (!cy) return;
    const node = cy.getElementById(id);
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

    setSelected({ id, degree: node.degree(false) });
  }

  function clearVisual() {
    const cy = cyRef.current;
    if (!cy) return;
    cy.elements().unselect().removeClass("faded").removeClass("hl");
    setSelected(null);
  }

  // ---- repaint in the theme on screen ----------------------------------------
  const theme = useTheme();
  useEffect(() => {
    cyRef.current?.style(subgraphStyle());
  }, [theme]);

  // ---- init Cytoscape once -------------------------------------------------
  useEffect(() => {
    if (!containerRef.current || cyRef.current) return;
    const cy = cytoscape({
      container: containerRef.current,
      style: subgraphStyle(),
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
      // A mouseout can still fire while the graph goes; its handler would touch a destroyed graph.
      cy.removeAllListeners();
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

    const labelAll = seed.nodeIds.size <= 14;
    seed.nodeIds.forEach((id) => {
      const major = labelAll || (degree[id] || 0) >= 3;
      els.push({
        data: { id, label: id, deg: Math.min(degree[id] || 1, 10) },
        classes: major ? "seed lbl" : "seed",
      });
    });
    seed.edges.forEach((e) => {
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
    if (focusEntityRef.current) applyFocus(focusEntityRef.current);
    else clearVisual();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [seed]);

  // ---- selection driven by shared focusEntity ------------------------------
  useEffect(() => {
    if (!cyRef.current) return;
    if (focusEntity) applyFocus(focusEntity);
    else clearVisual();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [focusEntity]);

  // ---- register hover-pulse bridge for the answer --------------------------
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

      {!selected && <div className={styles.hint}>Click a node to light its links</div>}

      {selected && (
        <div className={styles.inspector} role="region" aria-label="Selected node">
          <div className={styles.inspectorHead}>
            <span className={styles.inspectorTitle}>{selected.id}</span>
            <button type="button" className={styles.inspectorClose} onClick={() => clearReframe()}>
              Clear selection
            </button>
          </div>
          <div className={styles.inspectorMeta}>{selected.degree} links in this answer</div>
        </div>
      )}
    </div>
  );
}
