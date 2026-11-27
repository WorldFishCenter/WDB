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
      <div className={styles.modalContainer} onClick={(e) => e.stopPropagation()}>
        <header className={styles.modalHeader}>
          <div className={styles.modalBrand}>
            <span className={styles.modalTitle}>WDB Knowledge Graph Explorer</span>
            <span className={styles.modalSubtitle}>
              Interactive network visualization of WDB initiatives &amp; concepts
            </span>
          </div>
          <button className={styles.modalCloseBtn} onClick={onClose} aria-label="Close explorer">
            ✕
          </button>
        </header>

        <div className={styles.modalMain}>
          <div className={styles.modalGraphWrap}>
            {graphError ? (
              <div className={styles.emptyInfo} style={{ padding: 32 }}>
                <strong>Knowledge graph unavailable.</strong> {graphError}
              </div>
            ) : (
              <div ref={containerRef} className={styles.modalCanvas} />
            )}

            <div className={styles.globalControls}>
              <button onClick={() => zoomBy(1.25)} title="Zoom In" aria-label="Zoom In">+</button>
              <button onClick={() => zoomBy(0.8)} title="Zoom Out" aria-label="Zoom Out">−</button>
              <button onClick={fit} title="Fit View" aria-label="Fit View">⟲</button>
            </div>
          </div>

          <div className={styles.modalSidebar}>
            <div className={styles.searchSection}>
              <input
                type="text"
                placeholder="Search nodes..."
                value={searchQuery}
                onChange={(e) => {
                  setSearchQuery(e.target.value);
                  setShowSuggestions(true);
                }}
                onFocus={() => setShowSuggestions(true)}
                onBlur={() => setTimeout(() => setShowSuggestions(false), 200)}
              />
              {showSuggestions && searchMatches.length > 0 && (
                <div className={styles.searchResultsList}>
                  {searchMatches.map((m) => (
                    <div
                      key={m.id}
                      className={styles.searchResultItem}
                      onMouseDown={() => focusNode(m.id)}
                    >
                      {m.label}
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className={styles.infoSection}>
              <h3>Node Info</h3>
              {!selectedNodeId || !selectedMeta ? (
                <div className={styles.emptyInfo}>Click a node to inspect it</div>
              ) : (
                <div className={styles.infoContent}>
                  <div className={styles.nodeName}>{selectedMeta.label}</div>
                  <div className={styles.infoField}>
                    <strong>Type:</strong>{" "}
                    <span
                      className={styles.infoBadge}
                      style={{
                        backgroundColor: `${communityColor(selectedMeta.community)}22`,
                        color: communityColor(selectedMeta.community),
                      }}
                    >
                      {selectedMeta.file_type || "concept"}
                    </span>
                  </div>
                  <div className={styles.infoField}>
                    <strong>Community:</strong> {communityName(selectedMeta.community)}
                  </div>
                  <div className={styles.infoField}>
                    <strong>Degree:</strong> {degrees.get(selectedNodeId) ?? 0} connections
                  </div>
                  {selectedMeta.source_file && (
                    <div className={styles.infoField}>
                      <strong>Source file:</strong>{" "}
                      <span
                        className={styles.viewDocLink}
                        onClick={() => openSource(selectedMeta.source_file!)}
                      >
                        Open Note
                      </span>
                    </div>
                  )}
                  {selectedNeighbors.length > 0 && (
                    <div className={styles.neighborField}>
                      <strong>Neighbors ({selectedNeighbors.length}):</strong>
                      <div className={styles.neighborsList}>
                        {selectedNeighbors.map((nb) => (
                          <span
                            key={nb.id}
                            className={styles.neighborLink}
                            style={{ borderLeftColor: communityColor(nb.community) }}
                            onClick={() => focusNode(nb.id)}
                          >
                            {nb.label}
                          </span>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>

            <div className={styles.legendSection}>
              <h3>Initiatives / Communities</h3>
              <div className={styles.legendControls}>
                <label>
                  <input
                    type="checkbox"
                    className={styles.customCheckbox}
                    checked={hiddenCommunities.size === 0}
                    ref={(el) => {
                      if (el) {
                        el.indeterminate =
                          hiddenCommunities.size > 0 && hiddenCommunities.size < communities.length;
                      }
                    }}
                    onChange={(e) => toggleAllCommunities(e.target.checked)}
                  />
                  <span>Select All</span>
                </label>
              </div>
              <div className={styles.legendCheckList}>
                {communities.map((c) => {
                  const isChecked = !hiddenCommunities.has(c.id);
                  return (
                    <div
                      key={c.id}
                      className={`${styles.legendItem} ${!isChecked ? styles.dimmed : ""}`}
                      onClick={() => toggleCommunity(c.id)}
                    >
                      <input
                        type="checkbox"
                        className={styles.customCheckbox}
                        checked={isChecked}
                        onChange={() => {}}
                      />
                      <div className={styles.legendDot} style={{ backgroundColor: c.color }} />
                      <span className={styles.legendLabel} title={c.name}>
                        {c.name}
                      </span>
                      <span className={styles.legendCount}>{c.count}</span>
                    </div>
                  );
                })}
              </div>
            </div>

            <div className={styles.statsSection}>
              {visibleNodeCount} nodes &middot; {visibleLinkCount} edges &middot; {communities.length} communities
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
