"use client";

/**
 * Full-graph modal explorer powered by the shared Cytoscape + fcose engine and the session-level
 * `GraphDataProvider` (`useGraphData`). Replaces the forked SVG Verlet physics loop.
 */

import { useEffect, useMemo, useRef, useState } from "react";
import cytoscape, { type Core, type ElementDefinition } from "cytoscape";
import {
  communityColor,
  communityName,
  computeDegrees,
  prettifyId,
} from "@/lib/graphData";
import { useGraphData } from "@/lib/graphStore";
import { useSourceViewer } from "./source/SourceViewerProvider";
import { ensureFcose, fcoseOptions, GLOBAL_CY_STYLE } from "./graph/cyConfig";
import { Icon } from "./Icon";
import styles from "./graph.module.scss";

ensureFcose();

interface GlobalGraphExplorerProps {
  onClose: () => void;
}

export function GlobalGraphExplorer({ onClose }: GlobalGraphExplorerProps) {
  const { graph, nodeMeta, graphError } = useGraphData();
  const { openSource } = useSourceViewer();

  const containerRef = useRef<HTMLDivElement>(null);
  const cyRef = useRef<Core | null>(null);

  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [centerTargetId, setCenterTargetId] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [showSuggestions, setShowSuggestions] = useState(false);
  const [hiddenCommunities, setHiddenCommunities] = useState<Set<number>>(new Set());

  const degrees = useMemo(() => computeDegrees(graph), [graph]);

  // Adjacency index (O(1) neighbor lookup instead of O(N²) scans).
  const neighborsById = useMemo(() => {
    const adj = new Map<string, Set<string>>();
    if (!graph) return adj;
    for (const l of graph.links) {
      if (!adj.has(l.source)) adj.set(l.source, new Set());
      if (!adj.has(l.target)) adj.set(l.target, new Set());
      adj.get(l.source)!.add(l.target);
      adj.get(l.target)!.add(l.source);
    }
    return adj;
  }, [graph]);

  // Community breakdown with counts, sorted by size.
  const communities = useMemo(() => {
    if (!graph) return [];
    const counts = new Map<number, number>();
    for (const n of graph.nodes) {
      const c = typeof n.community === "number" ? n.community : 9;
      counts.set(c, (counts.get(c) ?? 0) + 1);
    }
    return [...counts.entries()]
      .sort((a, b) => b[1] - a[1])
      .map(([id, count]) => ({
        id,
        name: communityName(id),
        color: communityColor(id),
        count,
      }));
  }, [graph]);

  // Escape closes the modal.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  // Mount & populate Cytoscape once per modal open / graph load.
  useEffect(() => {
    if (!containerRef.current || !graph) return;

    const els: ElementDefinition[] = [];
    for (const n of graph.nodes) {
      const comm = typeof n.community === "number" ? n.community : 9;
      const deg = degrees.get(n.id) ?? 0;
      els.push({
        data: {
          id: n.id,
          label: n.label || prettifyId(n.id),
          community: comm,
          color: communityColor(comm),
          deg: Math.min(deg, 14),
        },
        classes: deg >= 5 ? "hub" : undefined,
      });
    }
    graph.links.forEach((l, i) => {
      els.push({
        data: {
          id: `g${i}:${l.source}->${l.target}`,
          source: l.source,
          target: l.target,
          relation: l.relation || "connected",
          confidence: l.confidence || "EXTRACTED",
        },
      });
    });

    const cy = cytoscape({
      container: containerRef.current,
      elements: els,
      style: GLOBAL_CY_STYLE,
      minZoom: 0.15,
      maxZoom: 3.5,
    });
    cyRef.current = cy;

    cy.on("tap", "node", (evt) => setSelectedNodeId(evt.target.id()));
    cy.on("tap", (evt) => {
      if (evt.target === cy) setSelectedNodeId(null);
    });
    cy.on("mouseover", "node", (evt) => evt.target.closedNeighborhood().addClass("showlabel"));
    cy.on("mouseout", "node", (evt) => evt.target.closedNeighborhood().removeClass("showlabel"));

    cy.layout(fcoseOptions("global", false)).run();

    const ro = new ResizeObserver(() => cy.resize());
    ro.observe(containerRef.current);

    return () => {
      ro.disconnect();
      cy.destroy();
      cyRef.current = null;
    };
  }, [graph, degrees]);

  // Apply community visibility filter, selection highlight, and deferred camera center in order
  // so unhiding a community always precedes centering and hiding a selected node never leaves the
  // rest of the graph faded.
  useEffect(() => {
    const cy = cyRef.current;
    if (!cy) return;
    cy.batch(() => {
      cy.nodes().forEach((n) => {
        const hidden = hiddenCommunities.has(n.data("community"));
        n.toggleClass("hidden", hidden);
      });
      cy.edges().forEach((e) => {
        const hidden = e.source().hasClass("hidden") || e.target().hasClass("hidden");
        e.toggleClass("hidden", hidden);
      });
      cy.elements().unselect().removeClass("faded").removeClass("hl");
      if (selectedNodeId) {
        const node = cy.getElementById(selectedNodeId);
        if (!node.empty() && !node.hasClass("hidden")) {
          node.select();
          const hood = node.closedNeighborhood();
          cy.elements().addClass("faded");
          hood.removeClass("faded");
          node.connectedEdges().removeClass("faded").addClass("hl");
        }
      }
    });

    if (centerTargetId) {
      const node = cy.getElementById(centerTargetId);
      if (!node.empty() && !node.hasClass("hidden")) {
        cy.animate({ center: { eles: node }, zoom: Math.max(cy.zoom(), 1.35) }, { duration: 240 });
      }
      setCenterTargetId(null);
    }
  }, [hiddenCommunities, selectedNodeId, centerTargetId]);

  function focusNode(id: string) {
    const meta = nodeMeta.get(id);
    if (meta && hiddenCommunities.has(meta.community)) {
      setHiddenCommunities((prev) => {
        const next = new Set(prev);
        next.delete(meta.community);
        return next;
      });
    }
    setSelectedNodeId(id);
    setCenterTargetId(id);
    setShowSuggestions(false);
    setSearchQuery(meta?.label || prettifyId(id));
  }

  const searchMatches = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q || !graph) return [];
    return graph.nodes
      .map((n) => ({ id: n.id, label: n.label || prettifyId(n.id) }))
      .filter((n) => n.label.toLowerCase().includes(q) || n.id.toLowerCase().includes(q))
      .slice(0, 10);
  }, [graph, searchQuery]);

  const selectedMeta = selectedNodeId ? nodeMeta.get(selectedNodeId) : undefined;
  const selectedNeighbors = useMemo(() => {
    if (!selectedNodeId) return [];
    const ids = neighborsById.get(selectedNodeId);
    if (!ids) return [];
    return [...ids]
      .map((id) => {
        const m = nodeMeta.get(id);
        return {
          id,
          label: m?.label || prettifyId(id),
          community: m?.community ?? 9,
        };
      })
      .sort((a, b) => a.label.localeCompare(b.label));
  }, [selectedNodeId, neighborsById, nodeMeta]);

  const { visibleNodeCount, visibleLinkCount } = useMemo(() => {
    if (!graph) return { visibleNodeCount: 0, visibleLinkCount: 0 };
    const visNodes = new Set<string>();
    for (const n of graph.nodes) {
      const c = typeof n.community === "number" ? n.community : 9;
      if (!hiddenCommunities.has(c)) visNodes.add(n.id);
    }
    let links = 0;
    for (const l of graph.links) {
      if (visNodes.has(l.source) && visNodes.has(l.target)) links++;
    }
    return { visibleNodeCount: visNodes.size, visibleLinkCount: links };
  }, [graph, hiddenCommunities]);

  function toggleCommunity(id: number) {
    setHiddenCommunities((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  function toggleAllCommunities(checked: boolean) {
    if (checked) setHiddenCommunities(new Set());
    else setHiddenCommunities(new Set(communities.map((c) => c.id)));
  }

  const zoomBy = (factor: number) => {
    const cy = cyRef.current;
    if (!cy) return;
    cy.zoom({ level: cy.zoom() * factor, renderedPosition: { x: cy.width() / 2, y: cy.height() / 2 } });
  };
  const fit = () => cyRef.current?.fit(undefined, 40);

  return (
    <div className={styles.modalOverlay} onClick={onClose}>
      <div
        className={styles.modalContainer}
        onClick={(e) => e.stopPropagation()}
        role="dialog"
        aria-modal="true"
        aria-labelledby="explorer-title"
      >
        <header className={styles.modalHeader}>
          <div className={styles.modalBrand}>
            <h2 id="explorer-title" className={styles.modalTitle}>
              The knowledge graph
            </h2>
            <p className={styles.modalSubtitle}>
              Every initiative, dataset, document and concept in WDB, and how they connect.
            </p>
          </div>
          <button type="button" className={styles.modalCloseBtn} onClick={onClose} autoFocus>
            Close
          </button>
        </header>

        <div className={styles.modalMain}>
          <div className={styles.modalGraphWrap}>
            {graphError ? (
              <p className={styles.emptyInfo}>
                <strong>The knowledge graph could not be loaded.</strong> {graphError}
              </p>
            ) : (
              <div ref={containerRef} className={styles.modalCanvas} />
            )}

            <div className={styles.globalControls}>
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
          </div>

          <div className={styles.modalSidebar}>
            <div className={styles.searchSection}>
              <label htmlFor="graph-search" className={styles.sideLabel}>
                Find in the graph
              </label>
              <input
                id="graph-search"
                type="search"
                placeholder="Name of a project, dataset, place…"
                value={searchQuery}
                autoComplete="off"
                onChange={(e) => {
                  setSearchQuery(e.target.value);
                  setShowSuggestions(true);
                }}
                onFocus={() => setShowSuggestions(true)}
                onBlur={() => setTimeout(() => setShowSuggestions(false), 200)}
              />
              {showSuggestions && searchMatches.length > 0 && (
                <ul className={styles.searchResultsList}>
                  {searchMatches.map((m) => (
                    <li key={m.id}>
                      <button
                        type="button"
                        className={styles.searchResultItem}
                        onMouseDown={() => focusNode(m.id)}
                        onClick={() => focusNode(m.id)}
                      >
                        {m.label}
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>

            <div className={styles.infoSection}>
              {!selectedNodeId || !selectedMeta ? (
                <p className={styles.emptyInfo}>Click a node, or search, to see what the graph records about it.</p>
              ) : (
                <div className={styles.infoContent}>
                  <h3 className={styles.nodeName}>{selectedMeta.label}</h3>
                  <p className={styles.infoField}>
                    <span className={styles.infoBadge} style={{ backgroundColor: communityColor(selectedMeta.community) }} aria-hidden />
                    {selectedMeta.file_type || "concept"} · {communityName(selectedMeta.community)} ·{" "}
                    {degrees.get(selectedNodeId) ?? 0} connections
                  </p>
                  {selectedMeta.source_file && (
                    <button type="button" className={styles.viewDocLink} onClick={() => openSource(selectedMeta.source_file!)}>
                      Open its note
                    </button>
                  )}
                  {selectedNeighbors.length > 0 && (
                    <div className={styles.neighborField}>
                      <p className={styles.sideLabel}>Connected to ({selectedNeighbors.length})</p>
                      <ul className={styles.neighborsList}>
                        {selectedNeighbors.map((nb) => (
                          <li key={nb.id}>
                            <button type="button" className={styles.neighborLink} onClick={() => focusNode(nb.id)}>
                              <span
                                className={styles.legendDot}
                                style={{ backgroundColor: communityColor(nb.community) }}
                                aria-hidden
                              />
                              {nb.label}
                            </button>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>
              )}
            </div>

            <fieldset className={styles.legendSection}>
              <legend className={styles.sideLabel}>Initiatives shown</legend>
              <label className={styles.legendControls}>
                <input
                  type="checkbox"
                  className={styles.customCheckbox}
                  checked={hiddenCommunities.size === 0}
                  ref={(el) => {
                    if (el) {
                      el.indeterminate = hiddenCommunities.size > 0 && hiddenCommunities.size < communities.length;
                    }
                  }}
                  onChange={(e) => toggleAllCommunities(e.target.checked)}
                />
                <span>All initiatives</span>
              </label>
              <div className={styles.legendCheckList}>
                {communities.map((c) => {
                  const isChecked = !hiddenCommunities.has(c.id);
                  return (
                    <label key={c.id} className={`${styles.legendItem} ${!isChecked ? styles.dimmed : ""}`}>
                      <input
                        type="checkbox"
                        className={styles.customCheckbox}
                        checked={isChecked}
                        onChange={() => toggleCommunity(c.id)}
                      />
                      <span className={styles.legendDot} style={{ backgroundColor: c.color }} aria-hidden />
                      <span className={styles.legendLabel} title={c.name}>
                        {c.name}
                      </span>
                      <span className={styles.legendCount}>{c.count}</span>
                    </label>
                  );
                })}
              </div>
            </fieldset>

            <p className={styles.statsSection}>
              {visibleNodeCount.toLocaleString("en")} entities · {visibleLinkCount.toLocaleString("en")} links ·{" "}
              {communities.length} initiatives
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
