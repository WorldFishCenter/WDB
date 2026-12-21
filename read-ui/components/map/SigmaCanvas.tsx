"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Sigma from "sigma";
import { layerDashed, layerPlain, pathCurved, pathLine, sdfCircle } from "sigma/rendering";
import { layerBorder } from "@sigma/node-border";
import { CATEGORY_SINGULAR, count, neighbourhood, type Category, type MapData, type MapModel } from "@/lib/mapData";
import {
  buildMapGraph,
  computeEgoLayout,
  findShortestPath,
  type BuiltMapGraph,
  type EgoLayout,
  type MapEdgeAttrs,
  type MapFocus,
  type MapNodeAttrs,
  type PathResult,
} from "@/lib/mapLayout";
import { Icon } from "../Icon";
import { useTheme } from "../graph/cyConfig";
import m from "./map.module.scss";

const reduced = () =>
  typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

interface Palette {
  paper: string;
  frameFill: string;
  frameFillActive: string;
  frameBorder: string;
  frameBorderActive: string;
  labelBg: string;
  ground: string;
  ink: string;
  ink2: string;
  ink3: string;
  inkMuted: string;
  rule: string;
  ruleStrong: string;
  ruleInput: string;
  inferred: string;
  inferredLine: string;
}

function readPalette(dark: boolean): Palette {
  const s = getComputedStyle(document.documentElement);
  const tok = (name: string, fallback: string) => s.getPropertyValue(`--wf-${name}`).trim() || fallback;
  return {
    paper: tok("paper", dark ? "#161719" : "#ffffff"),
    frameFill: tok("frame-fill", dark ? "rgba(22, 23, 25, 0.52)" : "rgba(255, 255, 255, 0.56)"),
    frameFillActive: tok("frame-fill-active", dark ? "rgba(22, 23, 25, 0.82)" : "rgba(255, 255, 255, 0.84)"),
    frameBorder: tok("frame-border", dark ? "rgba(255, 255, 255, 0.09)" : "rgba(24, 25, 27, 0.10)"),
    frameBorderActive: tok("frame-border-active", dark ? "rgba(255, 255, 255, 0.26)" : "rgba(24, 25, 27, 0.28)"),
    labelBg: tok("label-bg", dark ? "rgba(22, 23, 25, 0.70)" : "rgba(255, 255, 255, 0.72)"),
    ground: tok("ground", dark ? "#1d1e21" : "#f7f7f8"),
    ink: tok("ink", dark ? "#ededef" : "#18191b"),
    ink2: tok("ink-2", dark ? "#d0d1d5" : "#34363a"),
    ink3: tok("ink-3", dark ? "#b4b6bc" : "#4b4e54"),
    inkMuted: tok("ink-muted", dark ? "#9c9ea5" : "#5e6168"),
    rule: tok("rule", dark ? "#26272b" : "#ececee"),
    ruleStrong: tok("rule-strong", dark ? "#313338" : "#dcdde1"),
    ruleInput: tok("rule-input", dark ? "#3d3f45" : "#cfd1d6"),
    inferred: tok("inferred", dark ? "#dcb45c" : "#81631a"),
    inferredLine: tok("inferred-line", dark ? "#a8873c" : "#b8963e"),
  };
}

function makeStyles(palette: Palette, font: string) {
  return {
    // Keep Sigma's stage container transparent so the under-canvas cluster frames show through.
    nodes: {
      x: { attribute: "x" as const },
      y: { attribute: "y" as const },
      size: { attribute: "size" as const, defaultValue: 7 },
      color: { attribute: "color" as const, defaultValue: "#7a5cc7" },
      label: { attribute: "label" as const },
      labelColor: palette.ink2,
      labelFont: font,
      labelSize: 12,
      labelPosition: "below" as const,
      labelVisibility: "auto" as const,
      labelBackgroundColor: palette.labelBg,
      labelBackgroundPadding: 2,
      backdropVisibility: "hidden" as const,
      borderSize: 1.5,
      borderColor: palette.paper,
      cursor: "pointer",
    },
    edges: {
      path: "curved",
      size: { attribute: "size" as const, defaultValue: 1 },
      color: palette.ruleInput,
      plainColor: palette.ruleInput,
      gapSize: 0,
      label: { attribute: "label" as const },
      labelColor: palette.ink3,
      labelFont: font,
      labelSize: 11,
      labelBackgroundColor: palette.labelBg,
      labelBackgroundPadding: 3,
      labelVisibility: "hidden" as const,
      cursor: "pointer",
    },
  };
}

function clampHoverCard(frame: HTMLDivElement, card: HTMLDivElement, x: number, y: number) {
  const rect = frame.getBoundingClientRect();
  const cardW = card.offsetWidth || 240;
  const cardH = card.offsetHeight || 72;
  const left = Math.min(Math.max(12, x + 14), Math.max(12, rect.width - cardW - 12));
  const top = y + 16 + cardH > rect.height - 12 ? Math.max(12, y - cardH - 12) : y + 16;
  card.style.transform = `translate3d(${Math.round(left)}px, ${Math.round(top)}px, 0)`;
}

function fitCameraToNodes(
  sigma: Sigma<MapNodeAttrs, MapEdgeAttrs>,
  nodeIds: Iterable<string>,
  animate: boolean,
  paddingFactor = 1.32,
) {
  const pts: { x: number; y: number }[] = [];
  const graph = sigma.getGraph();
  for (const id of nodeIds) {
    if (!graph.hasNode(id)) continue;
    const attrs = graph.getNodeAttributes(id);
    pts.push(sigma.graphToFramedGraph({ x: attrs.x, y: attrs.y }));
  }
  const duration = animate && !reduced() ? 280 : 0;
  const camera = sigma.getCamera();

  if (pts.length === 0) {
    camera.animate({ x: 0.5, y: 0.5, ratio: 1 }, { duration });
    return;
  }
  if (pts.length === 1) {
    camera.animate({ x: pts[0].x, y: pts[0].y, ratio: 0.28 }, { duration });
    return;
  }

  let minX = Infinity;
  let maxX = -Infinity;
  let minY = Infinity;
  let maxY = -Infinity;
  for (const p of pts) {
    if (p.x < minX) minX = p.x;
    if (p.x > maxX) maxX = p.x;
    if (p.y < minY) minY = p.y;
    if (p.y > maxY) maxY = p.y;
  }
  const { width, height } = sigma.getDimensions();
  const aspect = width > 0 && height > 0 ? width / height : 1;
  const spanX = Math.max(0.06, maxX - minX);
  const spanY = Math.max(0.06, maxY - minY);
  const ratioX = aspect >= 1 ? spanX / aspect : spanX;
  const ratioY = aspect >= 1 ? spanY : spanY * aspect;
  const ratio = Math.min(2.6, Math.max(0.16, Math.max(ratioX, ratioY) * paddingFactor));

  camera.animate({ x: (minX + maxX) / 2, y: (minY + maxY) / 2, ratio }, { duration });
}

function drawRoundedRect(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  w: number,
  h: number,
  r: number,
) {
  const rad = Math.min(r, w / 2, h / 2);
  ctx.beginPath();
  ctx.moveTo(x + rad, y);
  ctx.arcTo(x + w, y, x + w, y + h, rad);
  ctx.arcTo(x + w, y + h, x, y + h, rad);
  ctx.arcTo(x, y + h, x, y, rad);
  ctx.arcTo(x, y, x + w, y, rad);
  ctx.closePath();
}

type HoverTarget = { kind: "node"; id: string } | { kind: "edge"; key: string } | null;

interface RenderState {
  built: BuiltMapGraph;
  hidden: Set<Category>;
  showUnlinked: boolean;
  showCrossCluster: boolean;
  focus: MapFocus;
  lit: Set<string> | null;
  ego: EgoLayout | null;
  pathResult: PathResult | null;
  pathEdgeSet: Set<string> | null;
  hover: HoverTarget;
  hoveredCluster: number | null;
  hoverNeighbours: Set<string> | null;
  palette: Palette;
}

export function SigmaCanvas({
  model,
  data,
  focus,
  depth,
  hidden,
  showUnlinked,
  onToggleUnlinked,
  onFocus,
}: {
  model: MapModel;
  data: MapData;
  focus: MapFocus;
  depth: 1 | 2;
  hidden: Set<Category>;
  showUnlinked: boolean;
  onToggleUnlinked: () => void;
  onFocus: (f: MapFocus) => void;
}) {
  const frameRef = useRef<HTMLDivElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);
  const underCanvasRef = useRef<HTMLCanvasElement>(null);
  const labelLayerRef = useRef<HTMLDivElement>(null);
  const hoverCardRef = useRef<HTMLDivElement>(null);
  const pointerPosRef = useRef<{ x: number; y: number }>({ x: 0, y: 0 });
  const sigmaRef = useRef<Sigma<MapNodeAttrs, MapEdgeAttrs> | null>(null);

  const [hover, setHover] = useState<HoverTarget>(null);
  const [hoveredCluster, setHoveredCluster] = useState<number | null>(null);
  const [showCrossCluster, setShowCrossCluster] = useState(true);

  const theme = useTheme();
  const onFocusRef = useRef(onFocus);
  useEffect(() => {
    onFocusRef.current = onFocus;
  }, [onFocus]);

  const built = useMemo(() => buildMapGraph(model, data), [model, data]);

  // Active Local Focus (Ego) layout when user enables Focus view on a selected thing.
  const ego = useMemo<EgoLayout | null>(() => {
    if (focus && "thing" in focus && focus.ego) {
      return computeEgoLayout(model, focus.thing, depth, hidden);
    }
    return null;
  }, [focus, model, depth, hidden]);

  // Active shortest-path calculation when user uses Path Finder (respects category filters).
  const pathResult = useMemo<PathResult | null>(() => {
    if (focus && "path" in focus && focus.path.from && focus.path.to) {
      return findShortestPath(built, focus.path.from, focus.path.to, hidden);
    }
    return null;
  }, [focus, built, hidden]);

  const pathEdgeSet = useMemo(() => (pathResult ? new Set(pathResult.edgeKeys) : null), [pathResult]);

  // Compute which nodes are lit by the active focus (thing, cluster, item, edge, or path).
  const lit = useMemo<Set<string> | null>(() => {
    if (ego) return ego.nodes;
    if (focus && "thing" in focus) {
      return neighbourhood(model, focus.thing, depth);
    }
    if (focus && "item" in focus) {
      return new Set(data.things.filter((t) => t.items.includes(focus.item)).map((t) => t.id));
    }
    if (focus && "cluster" in focus) {
      return new Set(model.clusters[focus.cluster]?.things || []);
    }
    if (focus && "edge" in focus) {
      const pair = built.pairs.get(focus.edge);
      return pair ? new Set([pair.source, pair.target]) : null;
    }
    if (focus && "path" in focus) {
      if (pathResult) return new Set(pathResult.nodeIds);
      const pts = [focus.path.from, focus.path.to].filter((x): x is string => Boolean(x));
      return pts.length ? new Set(pts) : null;
    }
    return null;
  }, [ego, focus, depth, model, data.things, built.pairs, pathResult]);

  const hoverNeighbours = useMemo(() => {
    if (!hover) return null;
    if (hover.kind === "node") {
      return new Set<string>([hover.id, ...(model.neighbours.get(hover.id) || [])]);
    }
    const pair = built.pairs.get(hover.key);
    return pair ? new Set<string>([pair.source, pair.target]) : null;
  }, [hover, model, built.pairs]);

  const stateRef = useRef<RenderState>({
    built,
    hidden,
    showUnlinked,
    showCrossCluster,
    focus,
    lit,
    ego,
    pathResult,
    pathEdgeSet,
    hover,
    hoveredCluster,
    hoverNeighbours,
    palette: {
      paper: "#ffffff",
      frameFill: "rgba(255, 255, 255, 0.56)",
      frameFillActive: "rgba(255, 255, 255, 0.84)",
      frameBorder: "rgba(24, 25, 27, 0.10)",
      frameBorderActive: "rgba(24, 25, 27, 0.28)",
      labelBg: "rgba(255, 255, 255, 0.72)",
      ground: "#f7f7f8",
      ink: "#18191b",
      ink2: "#34363a",
      ink3: "#4b4e54",
      inkMuted: "#5e6168",
      rule: "#ececee",
      ruleStrong: "#dcdde1",
      ruleInput: "#cfd1d6",
      inferred: "#81631a",
      inferredLine: "#b8963e",
    },
  });

  // Sync the under-canvas (cluster frames OR ego concentric guide rings) and clickable cluster header pills.
  const drawOverlayRef = useRef<() => void>(() => {});
  useEffect(() => {
    drawOverlayRef.current = () => {
      const sigma = sigmaRef.current;
      const canvas = underCanvasRef.current;
      if (!sigma || !canvas) return;
      const { width, height } = sigma.getDimensions();
      if (width <= 0 || height <= 0) return;

      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const targetW = Math.round(width * dpr);
      const targetH = Math.round(height * dpr);
      if (canvas.width !== targetW || canvas.height !== targetH) {
        canvas.width = targetW;
        canvas.height = targetH;
      }
      const ctx = canvas.getContext("2d");
      if (!ctx) return;

      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, width, height);

      const st = stateRef.current;
      const p = st.palette;
      const ratio = sigma.getCamera().ratio;

      // Mode 1: Local Focus (Ego) view — draw quiet concentric step rings.
      if (st.ego) {
        const center = sigma.graphToViewport({ x: 0, y: 0 });
        const edge1 = sigma.graphToViewport({ x: st.ego.ring1Radius, y: 0 });
        const r1Px = Math.hypot(edge1.x - center.x, edge1.y - center.y);

        ctx.save();
        ctx.setLineDash([4, 5]);
        ctx.lineWidth = 1;
        ctx.strokeStyle = p.ruleStrong;

        if (st.ego.ring1.size > 0 && r1Px > 12) {
          ctx.beginPath();
          ctx.arc(center.x, center.y, r1Px, 0, Math.PI * 2);
          ctx.stroke();

          ctx.setLineDash([]);
          ctx.font = `500 11px ${getComputedStyle(document.body).fontFamily || "Inter, sans-serif"}`;
          ctx.fillStyle = p.inkMuted;
          ctx.textAlign = "center";
          ctx.fillText("Direct", center.x, center.y - r1Px - 8);
        }

        if (st.ego.ring2.size > 0) {
          const edge2 = sigma.graphToViewport({ x: st.ego.ring2Radius, y: 0 });
          const r2Px = Math.hypot(edge2.x - center.x, edge2.y - center.y);
          if (r2Px > r1Px + 16) {
            ctx.setLineDash([4, 5]);
            ctx.beginPath();
            ctx.arc(center.x, center.y, r2Px, 0, Math.PI * 2);
            ctx.stroke();

            ctx.setLineDash([]);
            ctx.fillStyle = p.inkMuted;
            ctx.textAlign = "center";
            ctx.fillText("2 steps out", center.x, center.y - r2Px - 8);
          }
        }
        ctx.restore();

        // Hide cluster header pills in ego mode.
        const layer = labelLayerRef.current;
        if (layer) {
          for (const child of Array.from(layer.children) as HTMLElement[]) {
            child.style.display = "none";
          }
        }
        return;
      }

      // Mode 2: Full Map — draw crisp, distinctive rounded paper frames for each cluster island.
      const focusedCluster = st.focus && "cluster" in st.focus ? st.focus.cluster : null;
      const hasFocus = Boolean(st.lit);
      const labelLayer = labelLayerRef.current;

      // Semantic zoom: cluster header pills soften slightly when zoomed deep inside a single cluster.
      const semanticOpacity = ratio <= 0.28 ? 0.42 : ratio <= 0.48 ? 0.72 : 1;

      st.built.regions.forEach((region, idx) => {
        const hasVisibleNode = region.thingIds.some((id) => {
          const t = model.byId.get(id);
          return t && !st.hidden.has(t.category);
        });
        const pill = labelLayer?.children[idx] as HTMLElement | undefined;

        if (!hasVisibleNode) {
          if (pill) pill.style.display = "none";
          return;
        }

        // Convert world bounds to viewport rect (world Y goes up, viewport Y goes down).
        const tl = sigma.graphToViewport({ x: region.bounds.minX, y: region.bounds.maxY });
        const br = sigma.graphToViewport({ x: region.bounds.maxX, y: region.bounds.minY });
        const rx = tl.x;
        const ry = tl.y;
        const rw = Math.max(0, br.x - tl.x);
        const rh = Math.max(0, br.y - tl.y);

        // Skip off-screen frames quickly.
        if (rx + rw < -40 || ry + rh < -40 || rx > width + 40 || ry > height + 40) {
          if (pill) pill.style.display = "none";
          return;
        }

        const isClusterActive = focusedCluster !== null && region.clusterId === focusedCluster;
        const isClusterHovered = st.hoveredCluster !== null && region.clusterId === st.hoveredCluster;
        const containsLit =
          !hasFocus || isClusterActive || region.thingIds.some((id) => st.lit!.has(id));

        ctx.save();
        ctx.globalAlpha = containsLit ? 1 : 0.42;
        drawRoundedRect(ctx, rx, ry, rw, rh, 14);
        ctx.fillStyle = isClusterActive || isClusterHovered ? p.frameFillActive : p.frameFill;
        ctx.fill();

        if (region.id === "small") {
          ctx.setLineDash([4, 4]);
        }
        ctx.lineWidth = isClusterActive ? 1.5 : 1;
        ctx.strokeStyle = isClusterActive || isClusterHovered ? p.frameBorderActive : p.frameBorder;
        ctx.stroke();
        ctx.restore();

        // Figma-style floating frame title aligned cleanly flush-left above the frame's top edge.
        if (pill) {
          const tooSmall = rw < 46;
          if (tooSmall) {
            pill.style.display = "none";
          } else {
            pill.style.display = "";
            pill.style.transform = `translate3d(${Math.round(rx + 2)}px, ${Math.round(ry - 6)}px, 0) translateY(-100%)`;
            pill.style.maxWidth = `${Math.max(90, Math.round(rw - 4))}px`;
            pill.style.opacity = String(containsLit ? semanticOpacity : 0.35);
          }
        }
      });
    };
  }, [model]);

  // Mount Sigma once per built graph.
  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const dark = document.documentElement.dataset.theme === "dark";
    const palette = readPalette(dark);
    stateRef.current.palette = palette;
    const font = getComputedStyle(document.body).fontFamily || "Inter, sans-serif";

    const sigma = new Sigma<MapNodeAttrs, MapEdgeAttrs>(built.graph, el, {
      primitives: {
        nodes: {
          shapes: [sdfCircle()],
          variables: {
            borderSize: { type: "number", default: 1.5 },
            borderColor: { type: "color", default: palette.paper },
          },
          layers: [
            layerBorder({
              borders: [
                {
                  size: { attribute: "borderSize", default: 1.5 },
                  color: { attribute: "borderColor", default: palette.paper },
                  mode: "pixels",
                },
                { size: 0, color: { attribute: "color" }, fill: true },
              ],
            }),
          ],
        },
        edges: {
          paths: [pathCurved({ curvature: 0.12 }), pathLine()],
          variables: {
            plainColor: { type: "color", default: "#00000000" },
            gapSize: { type: "number", default: 0 },
          },
          layers: [
            layerPlain({ color: { attribute: "plainColor" } }),
            layerDashed({
              dashColor: { attribute: "color" },
              dashSize: { value: 6, mode: "pixels" },
              gapSize: { attribute: "gapSize", default: 0, mode: "pixels" },
              cap: "round",
            }),
          ],
        },
      },
      styles: makeStyles(palette, font) as never,
      settings: {
        renderLabels: true,
        renderEdgeLabels: false,
        edgeLabelAnchors: "allNodes",
        enableEdgeEvents: true,
        enableCameraRotation: false,
        enableCameraMouseRotation: false,
        minCameraRatio: 0.08,
        maxCameraRatio: 3.5,
        stagePadding: 54,
        labelDensity: 0.72,
        labelGridCellSize: 76,
        labelRenderedSizeThreshold: 6,
        allowInvalidContainer: true,
      },
      nodeReducer(key, display, attrs) {
        const st = stateRef.current;
        const p = st.palette;

        if (st.hidden.has(attrs.category)) {
          return { visibility: "hidden" };
        }
        if (st.ego && !st.ego.nodes.has(key)) {
          return { visibility: "hidden" };
        }
        if (attrs.isolated && !st.showUnlinked && !(st.lit && st.lit.has(key))) {
          return { visibility: "hidden" };
        }

        const isSelected = Boolean(st.focus && "thing" in st.focus && st.focus.thing === key);
        const isHovered = st.hover?.kind === "node" && st.hover.id === key;
        const isEdgeEnd = Boolean(
          st.focus &&
            "edge" in st.focus &&
            st.lit &&
            st.lit.has(key),
        );
        const isPathNode = Boolean(st.pathResult && st.lit && st.lit.has(key));
        const isLit = !st.lit || st.lit.has(key);
        const isHoverNear = !st.hoverNeighbours || st.hoverNeighbours.has(key);

        if (isSelected || isEdgeEnd || isPathNode) {
          return {
            opacity: 1,
            depth: "topNodes",
            zIndex: isSelected ? 35 : 28,
            labelVisibility: "visible",
            labelColor: p.ink,
            borderSize: isSelected ? 3 : 2.4,
            borderColor: p.ink,
          } as Partial<typeof display>;
        }

        if (isHovered) {
          return {
            opacity: 1,
            depth: "topNodes",
            zIndex: 30,
            labelVisibility: "visible",
            labelColor: p.ink,
            borderSize: 2.2,
            borderColor: p.ink,
          } as Partial<typeof display>;
        }

        if (!isLit) {
          return {
            opacity: 0.12,
            labelVisibility: "hidden",
            borderColor: p.ground,
          } as Partial<typeof display>;
        }

        if (st.hoverNeighbours && !isHoverNear) {
          return {
            opacity: 0.24,
            labelVisibility: "hidden",
            borderColor: p.ground,
          } as Partial<typeof display>;
        }

        // In Local Focus (Ego) mode, ring 1 is cleanly spaced radially so every ring-1 label is readable.
        const forceLabel = Boolean(
          (st.ego && st.ego.ring1.has(key)) ||
            (st.hover?.kind === "edge" && st.hoverNeighbours?.has(key)),
        );

        return {
          opacity: 1,
          depth: forceLabel ? "topNodes" : "nodes",
          zIndex: forceLabel ? 18 : attrs.major ? 8 : 1,
          labelVisibility: forceLabel ? "visible" : "auto",
          labelColor: p.ink2,
          borderSize: 1.5,
          borderColor: p.paper,
        } as Partial<typeof display>;
      },
      edgeReducer(key, display, attrs, _state, _gState, graph) {
        const st = stateRef.current;
        const p = st.palette;
        const source = graph.source(key);
        const target = graph.target(key);
        const sa = graph.getNodeAttributes(source);
        const ta = graph.getNodeAttributes(target);

        if (st.hidden.has(sa.category) || st.hidden.has(ta.category)) {
          return { visibility: "hidden" };
        }
        if (st.ego && (!st.ego.nodes.has(source) || !st.ego.nodes.has(target))) {
          return { visibility: "hidden" };
        }

        const isSelectedEdge = Boolean(st.focus && "edge" in st.focus && st.focus.edge === key);
        const isHoveredEdge = st.hover?.kind === "edge" && st.hover.key === key;
        const isPathEdge = Boolean(st.pathEdgeSet && st.pathEdgeSet.has(key));
        const isEgoDirect = Boolean(st.ego && (source === st.ego.center || target === st.ego.center));
        const isLitEdge = Boolean(
          !isSelectedEdge &&
            !st.pathEdgeSet &&
            st.lit &&
            st.lit.has(source) &&
            st.lit.has(target),
        );
        const isHoverNodeEdge = Boolean(
          st.hover?.kind === "node" && (source === st.hover.id || target === st.hover.id),
        );

        const baseColor = attrs.inferred ? p.inferredLine : p.ruleInput;
        const hiColor = attrs.inferred ? p.inferred : isPathEdge || isSelectedEdge ? p.ink : p.ink3;

        if (isSelectedEdge || isHoveredEdge || isPathEdge) {
          return {
            visibility: "visible",
            opacity: 1,
            size: Math.max(attrs.size, 2.1),
            color: hiColor,
            plainColor: attrs.inferred ? "rgba(0, 0, 0, 0)" : hiColor,
            gapSize: attrs.inferred ? 5 : 0,
            depth: "topEdges",
            zIndex: 25,
            labelVisibility: "visible",
          } as Partial<typeof display>;
        }

        if (isHoverNodeEdge || isLitEdge) {
          return {
            visibility: "visible",
            opacity: st.ego ? (isEgoDirect ? 0.92 : 0.48) : 0.92,
            size: Math.max(attrs.size, isEgoDirect ? 1.6 : 1.35),
            color: hiColor,
            plainColor: attrs.inferred ? "rgba(0, 0, 0, 0)" : hiColor,
            gapSize: attrs.inferred ? 4 : 0,
            depth: "topEdges",
            zIndex: isHoverNodeEdge ? 20 : 10,
            labelVisibility: isEgoDirect ? "visible" : "hidden",
          } as Partial<typeof display>;
        }

        // When focusing a specific thing, edge, path, or cluster, dim unrelated edges cleanly.
        if (st.lit) {
          if (attrs.crossCluster && !st.showCrossCluster) {
            return { visibility: "hidden" };
          }
          return {
            visibility: "visible",
            opacity: 0.08,
            size: 0.8,
            color: baseColor,
            plainColor: attrs.inferred ? "rgba(0, 0, 0, 0)" : baseColor,
            gapSize: attrs.inferred ? 4 : 0,
            depth: "edges",
            labelVisibility: "hidden",
          } as Partial<typeof display>;
        }

        // Resting overview: hide cross-cluster spaghetti unless toggled ON (or revealed on hover).
        if (attrs.crossCluster && !st.showCrossCluster) {
          return { visibility: "hidden" };
        }

        if (st.hoverNeighbours) {
          return {
            visibility: "visible",
            opacity: 0.16,
            size: 0.85,
            color: baseColor,
            plainColor: attrs.inferred ? "rgba(0, 0, 0, 0)" : baseColor,
            gapSize: attrs.inferred ? 4 : 0,
            depth: "edges",
            labelVisibility: "hidden",
          } as Partial<typeof display>;
        }

        return {
          visibility: "visible",
          opacity: attrs.crossCluster ? 0.34 : 0.78,
          size: attrs.crossCluster ? 0.9 : attrs.size,
          color: baseColor,
          plainColor: attrs.inferred ? "rgba(0, 0, 0, 0)" : baseColor,
          gapSize: attrs.inferred ? 4 : 0,
          depth: "edges",
          labelVisibility: "hidden",
        } as Partial<typeof display>;
      },
    });

    sigmaRef.current = sigma;

    sigma.on("clickNode", ({ node }) => {
      setHover(null);
      onFocusRef.current({ thing: node, ego: stateRef.current.ego ? true : undefined });
    });
    sigma.on("clickEdge", ({ edge }) => {
      setHover(null);
      onFocusRef.current({ edge });
    });
    sigma.on("clickStage", () => {
      setHover(null);
      onFocusRef.current(null);
    });
    sigma.on("enterNode", ({ node }) => setHover({ kind: "node", id: node }));
    sigma.on("leaveNode", () => setHover((cur) => (cur?.kind === "node" ? null : cur)));
    sigma.on("enterEdge", ({ edge }) => setHover({ kind: "edge", key: edge }));
    sigma.on("leaveEdge", () => setHover((cur) => (cur?.kind === "edge" ? null : cur)));
    sigma.on("afterRender", () => drawOverlayRef.current());

    // Initial framing: fit all connected nodes.
    const initialIds = built.graph.filterNodes((_, a) => !a.isolated || stateRef.current.showUnlinked);
    fitCameraToNodes(sigma, initialIds.length ? initialIds : built.graph.nodes(), false, 1.24);
    drawOverlayRef.current();

    const ro = new ResizeObserver(() => {
      sigma.resize();
      drawOverlayRef.current();
    });
    ro.observe(el);

    return () => {
      ro.disconnect();
      // Restore base positions if unmounted during Focus view so the cached graph stays clean.
      for (const [id, pt] of Object.entries(built.basePositions)) {
        if (built.graph.hasNode(id)) {
          built.graph.setNodeAttribute(id, "x", pt.x);
          built.graph.setNodeAttribute(id, "y", pt.y);
        }
      }
      sigma.kill();
      sigmaRef.current = null;
    };
  }, [built]);

  // Swap node coordinates cleanly when entering/updating/leaving Local Focus (Ego) mode.
  const wasEgoRef = useRef(false);
  useEffect(() => {
    const sigma = sigmaRef.current;
    if (!sigma) return;
    const graph = built.graph;

    if (ego) {
      wasEgoRef.current = true;
      for (const [id, pt] of Object.entries(ego.positions)) {
        if (graph.hasNode(id)) {
          graph.setNodeAttribute(id, "x", pt.x);
          graph.setNodeAttribute(id, "y", pt.y);
        }
      }
      sigma.setSetting("renderEdgeLabels", true);
      sigma.refresh();
      fitCameraToNodes(sigma, ego.nodes, true, 1.36);
      return;
    }

    if (wasEgoRef.current) {
      wasEgoRef.current = false;
      for (const [id, pt] of Object.entries(built.basePositions)) {
        if (graph.hasNode(id)) {
          graph.setNodeAttribute(id, "x", pt.x);
          graph.setNodeAttribute(id, "y", pt.y);
        }
      }
      sigma.setSetting("renderEdgeLabels", false);
      sigma.refresh();
      if (focus && "thing" in focus) {
        const near = neighbourhood(model, focus.thing, depth);
        fitCameraToNodes(sigma, near, true);
      } else {
        const ids = graph.filterNodes((_, a) => !hidden.has(a.category) && (!a.isolated || showUnlinked));
        fitCameraToNodes(sigma, ids.length ? ids : graph.nodes(), true, 1.24);
      }
    }
  }, [ego, built, focus, model, depth, hidden, showUnlinked]);

  // Enable edge labels in Path Finder or clicked-edge mode so relations read right on the lines.
  useEffect(() => {
    const sigma = sigmaRef.current;
    if (!sigma || ego) return;
    const wantEdgeLabels = Boolean(
      (focus && "edge" in focus) || (focus && "path" in focus && pathResult),
    );
    if (sigma.getSetting("renderEdgeLabels") !== wantEdgeLabels) {
      sigma.setSetting("renderEdgeLabels", wantEdgeLabels);
    }
  }, [focus, ego, pathResult]);

  // Repaint styles and under-canvas when theme flips.
  useEffect(() => {
    const sigma = sigmaRef.current;
    if (!sigma) return;
    const palette = readPalette(theme === "dark");
    stateRef.current.palette = palette;
    const font = getComputedStyle(document.body).fontFamily || "Inter, sans-serif";
    sigma.setStyles(makeStyles(palette, font) as never);
    sigma.refresh({ skipIndexation: true });
    drawOverlayRef.current();
  }, [theme]);

  // Refresh WebGL display whenever reactive filter/focus/hover state changes.
  useEffect(() => {
    stateRef.current.built = built;
    stateRef.current.hidden = hidden;
    stateRef.current.showUnlinked = showUnlinked;
    stateRef.current.showCrossCluster = showCrossCluster;
    stateRef.current.focus = focus;
    stateRef.current.lit = lit;
    stateRef.current.ego = ego;
    stateRef.current.pathResult = pathResult;
    stateRef.current.pathEdgeSet = pathEdgeSet;
    stateRef.current.hover = hover;
    stateRef.current.hoveredCluster = hoveredCluster;
    stateRef.current.hoverNeighbours = hoverNeighbours;
    sigmaRef.current?.refresh({ skipIndexation: true });
    drawOverlayRef.current();
  }, [built, hidden, showUnlinked, showCrossCluster, focus, lit, ego, pathResult, pathEdgeSet, hover, hoveredCluster, hoverNeighbours]);

  // Smoothly frame the camera when focus changes (in full-map mode).
  useEffect(() => {
    const sigma = sigmaRef.current;
    if (!sigma || ego || !lit) return;
    const visibleLit = [...lit].filter((id) => {
      const t = model.byId.get(id);
      return t && !hidden.has(t.category);
    });
    if (visibleLit.length > 0) fitCameraToNodes(sigma, visibleLit, true);
  }, [lit, ego, model, hidden]);

  // Refit cleanly when toggling unlinked things with no active focus.
  const prevUnlinked = useRef(showUnlinked);
  useEffect(() => {
    if (prevUnlinked.current === showUnlinked) return;
    prevUnlinked.current = showUnlinked;
    const sigma = sigmaRef.current;
    if (!sigma || focus) return;
    const ids = built.graph.filterNodes((_, a) => !hidden.has(a.category) && (!a.isolated || showUnlinked));
    fitCameraToNodes(sigma, ids, true, 1.24);
  }, [showUnlinked, built, hidden, focus]);

  // Position floating hover micro-card smoothly without triggering React re-renders on mousemove.
  const positionHoverCard = (clientX: number, clientY: number) => {
    const frame = frameRef.current;
    const card = hoverCardRef.current;
    if (!frame || !card) return;
    const rect = frame.getBoundingClientRect();
    const x = clientX - rect.left;
    const y = clientY - rect.top;
    pointerPosRef.current = { x, y };
    clampHoverCard(frame, card, x, y);
  };

  useEffect(() => {
    const frame = frameRef.current;
    const card = hoverCardRef.current;
    if (!hover || !frame || !card) return;
    clampHoverCard(frame, card, pointerPosRef.current.x, pointerPosRef.current.y);
  }, [hover]);

  const zoomBy = (factor: number) => {
    const sigma = sigmaRef.current;
    if (!sigma) return;
    const duration = reduced() ? 0 : 180;
    if (factor > 1) sigma.getCamera().zoomIn({ factor, duration });
    else sigma.getCamera().zoomOut({ factor: 1 / factor, duration });
  };

  const resetFit = () => {
    const sigma = sigmaRef.current;
    if (!sigma) return;
    if (ego) {
      fitCameraToNodes(sigma, ego.nodes, true, 1.36);
      return;
    }
    const ids = built.graph.filterNodes((_, a) => !hidden.has(a.category) && (!a.isolated || showUnlinked));
    fitCameraToNodes(sigma, ids.length ? ids : built.graph.nodes(), true, 1.24);
  };

  const focusedCluster = focus && "cluster" in focus ? focus.cluster : null;

  // Hover card data.
  const hoverNode = hover?.kind === "node" ? model.byId.get(hover.id) : null;
  const hoverEdge = hover?.kind === "edge" ? built.pairs.get(hover.key) : null;

  return (
    <div
      ref={frameRef}
      className={m.canvasFrame}
      onMouseMove={(e) => {
        const rect = frameRef.current?.getBoundingClientRect();
        if (rect) {
          pointerPosRef.current = { x: e.clientX - rect.left, y: e.clientY - rect.top };
        }
        if (hover) positionHoverCard(e.clientX, e.clientY);
      }}
    >
      <canvas ref={underCanvasRef} className={m.underCanvas} aria-hidden />
      <div
        ref={containerRef}
        className={m.canvas}
        role="img"
        aria-label="The knowledge base as an interactive map of connected clusters. The List view shows the same things in order."
      />

      {/* Clickable cluster frame headers synced on Sigma afterRender (zero re-renders on pan/zoom). */}
      <div ref={labelLayerRef} className={m.clusterLabels} aria-label="Cluster regions">
        {built.regions.map((region) => {
          const clickable = region.clusterId !== null;
          const active = clickable && focusedCluster === region.clusterId;
          return clickable ? (
            <button
              key={String(region.id)}
              type="button"
              className={`${m.clusterTitle} ${active ? m.clusterTitleOn : ""}`}
              aria-pressed={active}
              title={`${region.name} (${count(region.thingCount, "thing")} · ${count(region.itemCount, "item")})`}
              onMouseEnter={() => setHoveredCluster(region.clusterId)}
              onMouseLeave={() => setHoveredCluster((c) => (c === region.clusterId ? null : c))}
              onClick={() =>
                onFocus(active ? null : { cluster: region.clusterId! })
              }
            >
              {active && <span className={m.clusterActiveDot} aria-hidden />}
              <span className={m.clusterTitleName}>{region.name}</span>
              <span className={m.clusterTitleCount}>{region.thingCount}</span>
            </button>
          ) : (
            <span key={String(region.id)} className={m.clusterTitleStatic}>
              {region.name}
            </span>
          );
        })}
      </div>

      {/* Floating hover micro-card for nodes and edges */}
      {hoverNode && (
        <div ref={hoverCardRef} className={m.hoverCard} role="tooltip">
          <div className={m.hoverHead}>
            <span
              className={m.swatch}
              style={{ background: built.graph.getNodeAttribute(hoverNode.id, "color") }}
              aria-hidden
            />
            <span className={m.hoverTitle}>{hoverNode.name}</span>
          </div>
          <p className={m.hoverMeta}>
            {CATEGORY_SINGULAR[hoverNode.category]} · {count(hoverNode.items.length, "item")} ·{" "}
            {count((model.linksOf.get(hoverNode.id) || []).length, "link")}
            {model.clusterOf.get(hoverNode.id) !== undefined && (
              <> · {model.clusters[model.clusterOf.get(hoverNode.id)!].name}</>
            )}
          </p>
          {hoverNode.description && <p className={m.hoverDesc}>{hoverNode.description}</p>}
        </div>
      )}

      {hoverEdge && (() => {
        const primary = hoverEdge.links[0];
        const subj = model.byId.get(primary?.subject ?? hoverEdge.source)?.name;
        const obj = model.byId.get(primary?.object ?? hoverEdge.target)?.name;
        const basisLabel = hoverEdge.inferred
          ? "Inferred"
          : primary?.basis === "curated"
            ? "Curated"
            : "Stated";
        return (
          <div ref={hoverCardRef} className={m.hoverCard} role="tooltip">
            <div className={m.hoverEdgeLine}>
              <strong>{subj}</strong>{" "}
              <span className={hoverEdge.inferred ? m.relInferred : m.rel}>
                {hoverEdge.relationLabel || "linked to"}
              </span>{" "}
              <strong>{obj}</strong>
              {hoverEdge.inferred && <span className={m.tag}>inferred</span>}
            </div>
            <p className={m.hoverMeta}>
              {basisLabel} · {count(hoverEdge.links.length, "link")} · Click line to read quote
            </p>
          </div>
        );
      })()}

      {/* Local Focus (Ego) view floating banner */}
      {ego && (
        <div className={m.egoBanner}>
          <span>
            Focus view: <strong>{model.byId.get(ego.center)?.name}</strong>
          </span>
          <button
            type="button"
            className={m.egoExit}
            onClick={() => onFocus({ thing: ego.center, ego: false })}
          >
            Back to full map
          </button>
        </div>
      )}

      <div className={m.controls}>
        <button type="button" onClick={() => zoomBy(1.35)} aria-label="Zoom in" title="Zoom in">
          <Icon name="plus" size={16} />
        </button>
        <button type="button" onClick={() => zoomBy(1 / 1.35)} aria-label="Zoom out" title="Zoom out">
          <Icon name="minus" size={16} />
        </button>
        <button type="button" onClick={resetFit} aria-label="Show the whole map" title="Show the whole map">
          <Icon name="fit" size={16} />
        </button>
      </div>

      <div className={m.bottomBar}>
        <p className={m.hint} aria-hidden>
          <span className={m.keyLine} /> stated link{" "}
          <span className={`${m.keyLine} ${m.keyInferred}`} /> inferred: a lead
        </p>
        {!ego && (
          <button
            type="button"
            className={m.canvasToggle}
            aria-pressed={showCrossCluster}
            title="Show or hide links joining different clusters in the overview"
            onClick={() => setShowCrossCluster((v) => !v)}
          >
            {showCrossCluster ? "Hide cross-cluster links" : "Show cross-cluster links"}
          </button>
        )}
        {!ego && model.isolated.length > 0 && (
          <button
            type="button"
            className={`${m.canvasToggle} ${showUnlinked ? m.canvasToggleOn : ""}`}
            aria-pressed={showUnlinked}
            onClick={onToggleUnlinked}
          >
            {showUnlinked
              ? `Hide unlinked (${model.isolated.length})`
              : `Show unlinked (${model.isolated.length})`}
          </button>
        )}
      </div>
    </div>
  );
}
