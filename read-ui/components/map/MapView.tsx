"use client";

import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import cytoscape, { type Core, type ElementDefinition } from "cytoscape";
import { cleanQuote } from "@/lib/answerFormat";
import {
  analyse, CATEGORIES, count, graphQuery, neighbourhood, search, type Category, type MapData, type MapLink,
  type MapModel,
} from "@/lib/mapData";
import { Icon } from "../Icon";
import { cyColors, ensureFcose, useTheme } from "../graph/cyConfig";
import m from "./map.module.scss";

ensureFcose();

const COLOR = Object.fromEntries(CATEGORIES.map((c) => [c.id, c.color])) as Record<Category, string>;
const ONE: Record<Category, string> = {
  person: "Person", organisation: "Organisation", place: "Place", project: "Project",
  publication: "Publication", dataset: "Dataset", species: "Species", topic: "Topic",
};
const SHOWN = 8; // rows of a long panel list before "Show all"
const REGION = 3; // a cluster gets its own drawn region from this many things

type Focus = { thing: string } | { cluster: number } | { item: string } | null;

const reduced = () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

/** The whole knowledge base a reader may see, as clusters of things, with a list of the same data. */
export function MapView({ thing: asked, item: askedItem }: { thing?: string; item?: string }) {
  const [data, setData] = useState<MapData | null>(() => graphQuery().peek() ?? null);
  const [error, setError] = useState<string | null>(null);
  const [view, setView] = useState<"map" | "list">("map");
  const [focus, setFocus] = useState<Focus>(null);
  const [depth, setDepth] = useState<1 | 2>(1);
  const [hidden, setHidden] = useState<Set<Category>>(new Set());

  useEffect(() => {
    graphQuery().fetch().then(setData, (e: Error) => setError(e.message));
  }, []);
  const model = useMemo(() => (data ? analyse(data) : null), [data]);
  const thing = focus && "thing" in focus ? focus.thing : null;
  const focusedItem = focus && "item" in focus ? focus.item : null;

  // Search everywhere opens a thing here; an item page's "See on Map" opens all things of that item.
  const [opened, setOpened] = useState<string | undefined>();
  const target = asked ? `thing:${asked}` : askedItem ? `item:${askedItem}` : undefined;
  if (target && target !== opened && data) {
    if (asked && data.things.some((t) => t.id === asked)) {
      setOpened(target);
      setFocus({ thing: asked });
    } else if (askedItem && data.things.some((t) => t.items.includes(askedItem))) {
      setOpened(target);
      setFocus({ item: askedItem });
    }
  }

  if (error) return <div className={m.notice} role="alert">The map could not load: {error}</div>;
  if (!data || !model) return <div className={m.notice}>Drawing the map…</div>;
  if (!data.things.length)
    return (
      <div className={m.notice}>
        Nothing on the map yet. Things appear here once WDB has read the items you may see.{" "}
        <Link href="/add">Add an item</Link>
      </div>
    );

  return (
    <div className={m.page}>
      <main className={m.stage} aria-label={view === "map" ? "Map" : "List of things"}>
        {view === "map" ? (
          <Canvas model={model} data={data} focus={focus} depth={depth} hidden={hidden} onFocus={setFocus} />
        ) : (
          <ListView model={model} data={data} hidden={hidden} selected={thing} onSelect={(t) => setFocus({ thing: t })} />
        )}
      </main>
      <aside className={m.panel} aria-label="About the map">
        <div className={m.panelHead}>
          <h1 className={m.title}>Map of the knowledge base</h1>
          <p className={m.lead}>
            {count(data.things.length, "thing")} from {count(Object.keys(data.items).length, "item")}, joined by{" "}
            {count(data.links.length, "link")}: the organisation&apos;s items and your own.
          </p>
          <div className={m.tools}>
            <Search model={model} onPick={(t) => setFocus({ thing: t })} />
            <div className={m.segmented} role="group" aria-label="View">
              {(["map", "list"] as const).map((v) => (
                <button key={v} type="button" aria-pressed={view === v}
                        className={`${m.segBtn} ${view === v ? m.segOn : ""}`} onClick={() => setView(v)}>
                  {v === "map" ? "Map" : "List"}
                </button>
              ))}
            </div>
          </div>
        </div>
        {thing ? (
          <ThingPanel model={model} data={data} id={thing} depth={depth} setDepth={setDepth}
                      onSelect={(t) => setFocus({ thing: t })} onBack={() => setFocus(null)} />
        ) : focusedItem ? (
          <ItemPanel model={model} data={data} id={focusedItem}
                     onSelect={(t) => setFocus({ thing: t })} onBack={() => setFocus(null)} />
        ) : (
          <Overview model={model} data={data} hidden={hidden} setHidden={setHidden} focus={focus} onFocus={setFocus} />
        )}
      </aside>
    </div>
  );
}

// ---------------------------------------------------------------- the canvas
function Canvas({ model, data, focus, depth, hidden, onFocus }: {
  model: MapModel; data: MapData; focus: Focus; depth: 1 | 2; hidden: Set<Category>; onFocus: (f: Focus) => void; // a state setter: stable
}) {
  const ref = useRef<HTMLDivElement>(null);
  const cyRef = useRef<Core | null>(null);

  useEffect(() => {
    if (!ref.current) return;
    const font = getComputedStyle(document.body).fontFamily;
    const cy = cytoscape({ container: ref.current, elements: elements(model, data), style: style(font),
                           minZoom: 0.08, maxZoom: 3, wheelSensitivity: 0.3 });
    cyRef.current = cy;
    cy.on("tap", "node:childless", (e) => onFocus({ thing: e.target.id() }));
    cy.on("tap", "node:parent", (e) => {
      const c = e.target.data("cluster");
      onFocus(c === undefined ? null : { cluster: c });
    });
    cy.on("tap", (e) => e.target === cy && onFocus(null));
    cy.on("mouseover", "node:childless", (e) => e.target.closedNeighborhood().addClass("named"));
    cy.on("mouseout", "node:childless", (e) => e.target.closedNeighborhood().removeClass("named"));

    const kept = placed.get(model);
    if (kept) cy.nodes(":childless").positions((n) => kept[n.id()]);
    else {
      arrange(cy);
      placed.set(model, Object.fromEntries(cy.nodes(":childless").map((n) => [n.id(), { ...n.position() }])));
    }
    cy.fit(undefined, 32);
    let frame = 0;
    cy.on("zoom", () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => onScreen(cy));
    });
    onScreen(cy);

    const ro = new ResizeObserver(() => cy.resize());
    ro.observe(ref.current);
    return () => {
      cancelAnimationFrame(frame);
      ro.disconnect();
      // A mouseout can still fire while the graph goes; its handler would touch a destroyed graph.
      cy.removeAllListeners();
      cy.destroy();
      cyRef.current = null;
    };
  }, [model, data, onFocus]);

  // Repaint in the theme on screen.
  const theme = useTheme();
  useEffect(() => {
    cyRef.current?.style(style(getComputedStyle(document.body).fontFamily));
  }, [theme]);

  useEffect(() => {
    const cy = cyRef.current;
    if (!cy) return;
    cy.batch(() => {
      cy.nodes(":childless").forEach((n) => {
        n.toggleClass("off", hidden.has(n.data("category")));
      });
      cy.nodes(".region").forEach((r) => {
        r.toggleClass("off", r.children().not(".off").empty());
      });
    });
  }, [hidden]);

  useEffect(() => {
    const cy = cyRef.current;
    if (!cy) return;
    let lit: Set<string> | null = null;
    if (focus && "thing" in focus) lit = neighbourhood(model, focus.thing, depth);
    else if (focus && "item" in focus) lit = new Set(data.things.filter((t) => t.items.includes(focus.item)).map((t) => t.id));
    else if (focus) lit = new Set(model.clusters[focus.cluster].things);
    cy.batch(() => {
      cy.elements().removeClass("faded hl sel lit");
      cy.nodes(":childless").removeStyle("font-size border-width text-max-width");
      if (!lit) return;
      cy.elements().addClass("faded");
      const on = cy.nodes(":childless").filter((n) => lit!.has(n.id()));
      on.removeClass("faded");
      on.parents().removeClass("faded");
      on.edgesWith(on).removeClass("faded").addClass("hl");
      if (focus && "thing" in focus) {
        cy.getElementById(focus.thing).addClass("sel");
        on.not(".sel").sort((a, b) => b.data("items") - a.data("items")).slice(0, 15).addClass("lit");
      } else if (focus && "item" in focus) {
        on.sort((a, b) => b.data("items") - a.data("items")).slice(0, 20).addClass("lit");
      }
    });
    onScreen(cy);
    if (!lit) return;
    const on = cy.nodes(":childless").filter((n) => lit!.has(n.id()) && !n.hasClass("off"));
    if (!on.length) return;
    // The sheets come into the frame with their things, so their names are never cut off.
    const fit = { eles: on.length === 1 ? on : on.union(on.parents()), padding: on.length === 1 ? 160 : 40 };
    if (reduced()) cy.fit(fit.eles, fit.padding);
    else cy.animate({ fit }, { duration: 250, easing: "ease-out-cubic" });
  }, [focus, depth, model, data]);

  const zoom = (f: number) => {
    const cy = cyRef.current;
    if (cy) cy.zoom({ level: cy.zoom() * f, renderedPosition: { x: cy.width() / 2, y: cy.height() / 2 } });
  };

  return (
    <div className={m.canvasFrame}>
      <div ref={ref} className={m.canvas} role="img"
           aria-label="The knowledge base as a map of clusters. The List view shows the same things in order." />
      <div className={m.controls}>
        <button type="button" onClick={() => zoom(1.25)} aria-label="Zoom in" title="Zoom in"><Icon name="plus" size={16} /></button>
        <button type="button" onClick={() => zoom(0.8)} aria-label="Zoom out" title="Zoom out"><Icon name="minus" size={16} /></button>
        <button type="button" onClick={() => cyRef.current?.animate({ fit: { eles: cyRef.current.elements(), padding: 32 } }, { duration: reduced() ? 0 : 250 })}
                aria-label="Show the whole map" title="Show the whole map"><Icon name="fit" size={16} /></button>
      </div>
      <p className={m.hint} aria-hidden>
        <span className={m.keyLine} /> stated link <span className={`${m.keyLine} ${m.keyInferred}`} /> inferred: a lead
      </p>
    </div>
  );
}

// Each cluster is laid out on its own sheet, then the sheets are packed in rows, largest first, so
// no two overlap; small clusters share one sheet and the unlinked things fill the last, by category.
// Where each thing was laid out, per analysis: the Map shown again is the same map, drawn at once.
const placed = new WeakMap<MapModel, Record<string, cytoscape.Position>>();

function arrange(cy: Core) {
  const blocks = cy.nodes(".region[id != 'shelf']").map((r) => r.children());
  for (const b of blocks)
    b.union(b.edgesWith(b)).layout({
      name: "fcose", animate: false, randomize: true, fit: false, quality: "default",
      nodeSeparation: 75, idealEdgeLength: 70, nodeRepulsion: 8000, gravity: 0.35,
    } as cytoscape.LayoutOptions).run();
  const shelf = cy.$("#shelf").children();
  if (shelf.length) {
    const cols = Math.max(8, Math.round(Math.sqrt(shelf.length * 2.5)));
    shelf.layout({
      name: "grid", cols, fit: false, condense: true, avoidOverlap: true,
      boundingBox: { x1: 0, y1: 0, w: cols * 36, h: Math.ceil(shelf.length / cols) * 36 },
      sort: (a: cytoscape.NodeSingular, b: cytoscape.NodeSingular) =>
        a.data("category").localeCompare(b.data("category")) || a.data("label").localeCompare(b.data("label")),
    } as cytoscape.LayoutOptions).run();
    blocks.push(shelf);
  }
  const area = blocks.reduce((sum, b) => sum + b.boundingBox().w * b.boundingBox().h, 0);
  const width = Math.sqrt(area) * 1.5;
  const gap = 110; // room for each sheet's name above it
  let x = 0, y = 0, row = 0;
  for (const b of blocks) {
    const bb = b.boundingBox();
    // A narrow sheet still keeps room for most of its name.
    const w = Math.max(bb.w, String(b.parent().data("label") ?? "").length * 16 - 40);
    if (x > 0 && x + w > width) {
      x = 0;
      y += row + gap;
      row = 0;
    }
    b.shift({ x: x - bb.x1 + (w - bb.w) / 2, y: y - bb.y1 });
    x += w + gap;
    row = Math.max(row, bb.h);
  }
}

// Sheet names and borders, and the chosen thing's name and ring, stay one size on screen at any zoom.
function onScreen(cy: Core) {
  const z = cy.zoom();
  cy.batch(() => {
    cy.nodes(".region").forEach((r) => {
      r.style({ "font-size": 13 / z, "border-width": 1 / z, "text-margin-y": -6 / z,
                "text-background-padding": `${3 / z}px`, "text-max-width": `${r.width() + 60}px` });
    });
    cy.nodes(".sel").style({ "font-size": 13 / z, "border-width": 2.5 / z, "text-max-width": `${200 / z}px` });
    cy.nodes(".lit").style({ "font-size": 11 / z, "text-max-width": `${150 / z}px` });
  });
}

function elements(model: MapModel, data: MapData): ElementDefinition[] {
  const els: ElementDefinition[] = [];
  const regions = new Set(model.clusters.filter((c) => c.things.length >= REGION).map((c) => c.id));
  model.clusters.forEach((c) => {
    if (regions.has(c.id)) els.push({ data: { id: `c${c.id}`, label: c.name, cluster: c.id }, classes: "region" });
  });
  const small = model.clusters.length - regions.size;
  if (small) els.push({ data: { id: "small", label: `Small clusters (${small})` }, classes: "region" });
  if (model.isolated.length)
    els.push({ data: { id: "shelf", label: `Not linked to anything (${model.isolated.length})` }, classes: "region shelf" });

  const named = new Set([...model.byId.values()].sort((a, b) => b.items.length - a.items.length).slice(0, 24).map((t) => t.id));
  model.clusters.forEach((c) => named.add(c.lead));
  for (const t of data.things) {
    const c = model.clusterOf.get(t.id);
    const parent = c === undefined ? "shelf" : regions.has(c) ? `c${c}` : "small";
    els.push({
      data: { id: t.id, label: t.name, category: t.category, color: COLOR[t.category],
              items: t.items.length, size: 10 + 5 * Math.sqrt(t.items.length), parent },
      classes: named.has(t.id) ? "major" : "",
    });
  }
  // One drawn edge per pair; dashed only when every link of the pair is inferred.
  const pairs = new Map<string, { source: string; target: string; inferred: boolean }>();
  for (const l of data.links) {
    if (l.subject === l.object || !model.byId.has(l.subject) || !model.byId.has(l.object)) continue;
    const key = [l.subject, l.object].sort().join("|");
    const p = pairs.get(key);
    if (p) p.inferred &&= l.basis === "inferred";
    else pairs.set(key, { source: l.subject, target: l.object, inferred: l.basis === "inferred" });
  }
  pairs.forEach((p, key) => els.push({ data: { id: `e:${key}`, ...p } }));
  return els;
}

function style(font: string): cytoscape.StylesheetJson {
  const CY_COLORS = cyColors();
  return [
    {
      selector: "node",
      style: {
        "border-width": 1.5, "border-color": CY_COLORS.bgNode, "font-family": font,
        "font-size": 9, "font-weight": 600, color: CY_COLORS.textNode, "text-valign": "bottom",
        "text-margin-y": 4, "text-outline-width": 2.4, "text-outline-color": CY_COLORS.bgNode,
        "text-wrap": "ellipsis", "text-max-width": "120px", "min-zoomed-font-size": 9,
        "transition-property": "opacity", "transition-duration": 180,
      },
    },
    { selector: "node[label]", style: { label: "data(label)" } },
    { selector: "node[color]", style: { "background-color": "data(color)" } },
    { selector: "node[size]", style: { width: "data(size)", height: "data(size)" } },
    { selector: "node.major", style: { "font-size": 11, "min-zoomed-font-size": 9 } },
    { selector: "node.named, node.sel, node.lit", style: { "min-zoomed-font-size": 0, "z-index": 20 } },
    {
      selector: "node.region",
      style: {
        shape: "round-rectangle", "corner-radius": 10, "background-color": CY_COLORS.bgNode,
        "background-opacity": 1, "border-width": 1, "border-color": CY_COLORS.regionBorder, padding: 24,
        "font-size": 30, "font-weight": 600, color: CY_COLORS.textRegion, "text-valign": "top",
        "text-halign": "center", "text-outline-width": 0, "text-wrap": "ellipsis",
        "text-background-color": CY_COLORS.ground, "text-background-opacity": 1, "min-zoomed-font-size": 0,
      },
    },
    { selector: "node.shelf", style: { "background-color": CY_COLORS.ground, "border-style": "dashed", "border-color": CY_COLORS.borderNode } },
    { selector: "node.sel", style: { "border-width": 3, "border-color": CY_COLORS.textSeed, "z-index": 30 } },
    { selector: "node.off", style: { display: "none" } },
    { selector: ".faded", style: { opacity: 0.12 } },
    { selector: "node.region.faded", style: { opacity: 0.5 } },
    {
      selector: "edge",
      style: { width: 1, "line-color": CY_COLORS.edge, "curve-style": "haystack", opacity: 0.9,
               "transition-property": "opacity", "transition-duration": 180 },
    },
    { selector: "edge[?inferred]", style: { "line-style": "dashed", "line-color": CY_COLORS.inferredLine } },
    { selector: "edge.hl", style: { width: 1.25, "line-color": CY_COLORS.textRegion, "z-index": 10 } },
    { selector: "edge.hl[?inferred]", style: { "line-color": CY_COLORS.inferred } },
  ] as unknown as cytoscape.StylesheetJson;
}

// ---------------------------------------------------------------- search
function Search({ model, onPick }: { model: MapModel; onPick: (id: string) => void }) {
  const [q, setQ] = useState("");
  const [open, setOpen] = useState(false);
  const hits = useMemo(() => search(model, q), [model, q]);
  const pick = (id: string) => {
    onPick(id);
    setQ("");
    setOpen(false);
  };
  return (
    <div className={m.search} onBlur={(e) => !e.currentTarget.contains(e.relatedTarget) && setOpen(false)}>
      <Icon name="search" size={16} />
      <input type="search" value={q} placeholder="Find a thing" aria-label="Find a thing on the map"
             onChange={(e) => { setQ(e.target.value); setOpen(true); }}
             onKeyDown={(e) => {
               if (e.key === "Enter" && hits[0]) pick(hits[0].id);
               if (e.key === "Escape") setOpen(false);
             }} />
      {open && q.trim() && (
        <ul className={m.results} aria-label="Matching things">
          {hits.length ? hits.map((t) => (
            <li key={t.id}>
              <button type="button" onClick={() => pick(t.id)}>
                <Swatch category={t.category} /> <span>{t.name}</span>
                <span className={m.muted}>{ONE[t.category]}</span>
              </button>
            </li>
          )) : <li className={m.none}>No thing on the map is called that.</li>}
        </ul>
      )}
    </div>
  );
}

// ---------------------------------------------------------------- the panel, nothing selected
function Overview({ model, data, hidden, setHidden, focus, onFocus }: {
  model: MapModel; data: MapData; hidden: Set<Category>; setHidden: (h: Set<Category>) => void;
  focus: Focus; onFocus: (f: Focus) => void;
}) {
  const counts = new Map<Category, number>();
  data.things.forEach((t) => counts.set(t.category, (counts.get(t.category) || 0) + 1));
  const cluster = focus && "cluster" in focus ? focus.cluster : null;
  const thin = model.clusters.filter((c) => c.thin);
  const shown = (id: string) => !hidden.has(model.byId.get(id)!.category);
  const name = (id: string) => model.byId.get(id)!.name;
  const title = (id: string) => data.items[id]?.title || "Untitled";

  const toggle = (c: Category) => {
    const next = new Set(hidden);
    if (next.has(c)) next.delete(c);
    else next.add(c);
    setHidden(next);
  };

  return (
    <div className={m.sections}>
      <section aria-labelledby="map-categories">
        <h2 id="map-categories" className={m.h2}>Things by category</h2>
        <ul className={m.cats}>
          {CATEGORIES.filter((c) => counts.get(c.id)).map((c) => (
            <li key={c.id}>
              <label className={m.cat}>
                <input type="checkbox" checked={!hidden.has(c.id)} onChange={() => toggle(c.id)} />
                <Swatch category={c.id} />
                <span className={m.catName}>{c.label}</span>
                <span className={m.num}>{counts.get(c.id)}</span>
              </label>
            </li>
          ))}
        </ul>
        {hidden.size > 0 && (
          <button type="button" className={m.linkBtn} onClick={() => setHidden(new Set())}>Show every category</button>
        )}
      </section>

      <section aria-labelledby="map-clusters">
        <h2 id="map-clusters" className={m.h2}>Clusters</h2>
        <p className={m.note}>Things linked more to each other than to the rest, named by their main topic.</p>
        <Rows items={model.clusters} render={(c) => (
          <button type="button" className={m.row} aria-pressed={cluster === c.id}
                  onClick={() => onFocus(cluster === c.id ? null : { cluster: c.id })}>
            <span className={m.rowName}>{c.name}</span>
            <span className={m.muted}>{count(c.things.length, "thing")} · {count(c.items.length, "item")}</span>
          </button>
        )} />
      </section>

      <section aria-labelledby="map-bridges">
        <h2 id="map-bridges" className={m.h2}>Bridges</h2>
        <p className={m.note}>Things that link one cluster to another.</p>
        {model.bridges.length ? (
          <Rows items={model.bridges.filter((b) => shown(b.thing))} render={(b) => (
            <button type="button" className={m.row} onClick={() => onFocus({ thing: b.thing })}>
              <span className={m.rowName}><Swatch category={model.byId.get(b.thing)!.category} /> {name(b.thing)}</span>
              <span className={m.muted}>
                in {model.clusters[model.clusterOf.get(b.thing)!].name}, joins{" "}
                {b.clusters.map((c) => model.clusters[c].name).join(", ")}
              </span>
            </button>
          )} />
        ) : <p className={m.empty}>No thing links two clusters yet.</p>}
      </section>

      <section aria-labelledby="map-thin">
        <h2 id="map-thin" className={m.h2}>Thin clusters</h2>
        <p className={m.note}>Clusters that rest on two items or fewer: what the knowledge base knows here comes from little.</p>
        {thin.length ? (
          <Rows items={thin} render={(c) => (
            <button type="button" className={m.row} aria-pressed={cluster === c.id}
                    onClick={() => onFocus(cluster === c.id ? null : { cluster: c.id })}>
              <span className={m.rowName}>{c.name}</span>
              <span className={m.muted}>rests on {c.items.map(title).join("; ")}</span>
            </button>
          )} />
        ) : <p className={m.empty}>Every cluster rests on three items or more.</p>}
      </section>

      <section aria-labelledby="map-isolated">
        <h2 id="map-isolated" className={m.h2}>Not linked</h2>
        <p className={m.note}>
          {model.isolated.length
            ? `${count(model.isolated.length, "thing")} an item mentions, with no link to any other thing.`
            : "Every thing is linked to another."}
        </p>
        <Rows items={model.isolated.filter(shown)} render={(id) => (
          <button type="button" className={m.row} onClick={() => onFocus({ thing: id })}>
            <span className={m.rowName}><Swatch category={model.byId.get(id)!.category} /> {name(id)}</span>
          </button>
        )} />
      </section>
    </div>
  );
}

function Rows<T>({ items, render, className = m.rows }: {
  items: T[]; render: (x: T) => React.ReactNode; className?: string;
}) {
  const [all, setAll] = useState(false);
  if (!items.length) return null;
  return (
    <>
      <ul className={className}>
        {(all ? items : items.slice(0, SHOWN)).map((x, i) => <li key={i}>{render(x)}</li>)}
      </ul>
      {items.length > SHOWN && (
        <button type="button" className={m.linkBtn} onClick={() => setAll(!all)}>
          {all ? "Show fewer" : `Show all ${items.length}`}
        </button>
      )}
    </>
  );
}

// ---------------------------------------------------------------- the panel, one item
function ItemPanel({ model, data, id, onSelect, onBack }: {
  model: MapModel; data: MapData; id: string; onSelect: (id: string) => void; onBack: () => void;
}) {
  const item = data.items[id];
  const things = useMemo(
    () => data.things.filter((t) => t.items.includes(id)).sort((a, b) => b.items.length - a.items.length || a.name.localeCompare(b.name)),
    [data.things, id],
  );
  const links = useMemo(
    () => data.links.filter((l) => l.item === id && model.byId.has(l.subject) && model.byId.has(l.object)),
    [data.links, model.byId, id],
  );
  const ref = useRef<HTMLHeadingElement>(null);
  useEffect(() => ref.current?.focus(), [id]);

  return (
    <div className={m.sections}>
      <button type="button" className={m.linkBtn} onClick={onBack}>Back to the whole map</button>
      <header className={m.thingHead}>
        <h2 ref={ref} tabIndex={-1} className={m.thingName}>{item?.title || "Item"}</h2>
        <p className={m.muted}>
          {count(things.length, "thing")} on the map · {count(links.length, "link")} stated
        </p>
        <Link href={`/items/${id}`} className={m.ask}>Open item page</Link>
      </header>

      <section aria-labelledby="map-item-things">
        <h3 id="map-item-things" className={m.h2}>What it is about</h3>
        {things.length ? (
          <Rows items={things} render={(t) => (
            <button type="button" className={m.row} onClick={() => onSelect(t.id)}>
              <span className={m.rowName}><Swatch category={t.category} /> {t.name}</span>
              <span className={m.muted}>{ONE[t.category]}</span>
            </button>
          )} />
        ) : <p className={m.empty}>No thing on the map is linked to this item.</p>}
      </section>

      {links.length > 0 && (
        <section aria-labelledby="map-item-links">
          <h3 id="map-item-links" className={m.h2}>Links stated by this item</h3>
          <Rows items={links} className={m.links} render={(l) => {
            const s = model.byId.get(l.subject)!;
            const o = model.byId.get(l.object)!;
            return (
              <div className={m.link}>
                <p className={m.fact}>
                  <button type="button" className={m.thingLink} onClick={() => onSelect(s.id)}>
                    <Swatch category={s.category} /> {s.name}
                  </button>{" "}
                  <span className={l.basis === "inferred" ? m.relInferred : m.rel}>{l.relation}</span>{" "}
                  <button type="button" className={m.thingLink} onClick={() => onSelect(o.id)}>
                    <Swatch category={o.category} /> {o.name}
                  </button>
                </p>
              </div>
            );
          }} />
        </section>
      )}
    </div>
  );
}

// ---------------------------------------------------------------- the panel, one thing
function ThingPanel({ model, data, id, depth, setDepth, onSelect, onBack }: {
  model: MapModel; data: MapData; id: string; depth: 1 | 2; setDepth: (d: 1 | 2) => void;
  onSelect: (id: string) => void; onBack: () => void;
}) {
  const t = model.byId.get(id)!;
  const links = model.linksOf.get(id) || [];
  const c = model.clusterOf.get(id);
  const near = neighbourhood(model, id, depth).size - 1;
  const ref = useRef<HTMLHeadingElement>(null);
  useEffect(() => ref.current?.focus(), [id]);

  return (
    <div className={m.sections}>
      <button type="button" className={m.linkBtn} onClick={onBack}>Back to the whole map</button>
      <header className={m.thingHead}>
        <h2 ref={ref} tabIndex={-1} className={m.thingName}>{t.name}</h2>
        <p className={m.kind}>
          <Swatch category={t.category} /> {ONE[t.category]}{t.visibility === "private" && ", only you can see it"}
        </p>
        {t.aliases.length > 0 && <p className={m.muted}>Also called {t.aliases.join(", ")}</p>}
        {t.description && <p className={m.desc}>{t.description}</p>}
        <p className={m.muted}>
          Mentioned in {count(t.items.length, "item")} · {count(links.length, "link")}
          {c !== undefined && <> · in the cluster {model.clusters[c].name}</>}
        </p>
        <Link href={`/?q=${encodeURIComponent(`What does the knowledge base hold on ${t.name}?`)}`}
              className={m.ask}>Ask about this</Link>
      </header>

      {links.length > 0 && (
        <div className={m.depth}>
          <span id="map-depth">Show</span>
          <div className={m.segmented} role="group" aria-labelledby="map-depth">
            {([1, 2] as const).map((d) => (
              <button
                key={d}
                type="button"
                aria-pressed={depth === d}
                title={d === 1 ? "Directly connected to this" : "Also include connections of connections"}
                className={`${m.segBtn} ${depth === d ? m.segOn : ""}`}
                onClick={() => setDepth(d)}
              >
                {d === 1 ? "Direct" : "Up to 2 steps"}
              </button>
            ))}
          </div>
          <span className={m.muted}>{near} connected</span>
        </div>
      )}

      {links.length > 0 && (
        <section aria-labelledby="map-links">
          <h3 id="map-links" className={m.h2}>Links</h3>
          <Rows items={links} className={m.links} render={(l) => (
            <LinkRow link={l} self={id} model={model} data={data} onSelect={onSelect} />
          )} />
        </section>
      )}

      <section aria-labelledby="map-items">
        <h3 id="map-items" className={m.h2}>Items that mention it</h3>
        {t.items.length ? (
          <ul className={m.rows}>
            {t.items.map((i) => (
              <li key={i}>
                <Link href={`/items/${i}`} className={m.row}>
                  <span className={m.rowName}>{data.items[i]?.title || "Untitled"}</span>
                  <span className={m.muted}>{data.items[i]?.kind === "idea" ? "An idea, never cited as evidence" : data.items[i]?.kind}</span>
                </Link>
              </li>
            ))}
          </ul>
        ) : <p className={m.empty}>No item you may see mentions it.</p>}
      </section>
    </div>
  );
}

function LinkRow({ link, self, model, data, onSelect }: {
  link: MapLink; self: string; model: MapModel; data: MapData; onSelect: (id: string) => void;
}) {
  const other = link.subject === self ? link.object : link.subject;
  const o = model.byId.get(other)!;
  const end = (id: string) => id === self
    ? <span className={m.self}>{model.byId.get(id)!.name}</span>
    : <button type="button" className={m.thingLink} onClick={() => onSelect(other)}><Swatch category={o.category} /> {o.name}</button>;
  const inferred = link.basis === "inferred";
  return (
    <div className={m.link}>
      <p className={m.fact}>
        {end(link.subject)} <span className={inferred ? m.relInferred : m.rel}>{link.relation}</span> {end(link.object)}
        {inferred && <span className={m.tag}>inferred</span>}
      </p>
      <blockquote className={m.quote}>
        {link.basis === "curated"
          ? `Added by ${link.author_name || "a person"}${link.at ? `, ${link.at.slice(0, 10)}` : ""}: ${link.note}`
          : cleanQuote(link.quote)}
      </blockquote>
      <Link href={`/items/${link.item}`} className={m.source}>
        {data.items[link.item]?.kind === "idea" && "An idea, never cited as evidence: "}
        {data.items[link.item]?.title || "Untitled"}
      </Link>
    </div>
  );
}

// ---------------------------------------------------------------- the list view
function ListView({ model, data, hidden, selected, onSelect }: {
  model: MapModel; data: MapData; hidden: Set<Category>; selected: string | null; onSelect: (id: string) => void;
}) {
  const groups: [string, string, string[]][] = [
    ...model.clusters.map((c): [string, string, string[]] => [
      c.name, `${count(c.things.length, "thing")} from ${count(c.items.length, "item")}${c.thin ? ", a thin cluster" : ""}`, c.things]),
    ...(model.isolated.length ? [["Not linked to anything", "Things no link joins to another", model.isolated] as [string, string, string[]]] : []),
  ];
  return (
    <div className={m.list}>
      <p className={m.note}>The map&apos;s clusters in order, largest first. Choose a thing to see its links and items.</p>
      {groups.map(([name, meta, ids], g) => {
        const shown = ids.filter((id) => !hidden.has(model.byId.get(id)!.category));
        if (!shown.length) return null;
        return (
          <section key={g} aria-labelledby={`map-g${g}`} className={m.group}>
            <h2 id={`map-g${g}`} className={m.groupName}>{name}</h2>
            <p className={m.muted}>{meta}</p>
            <table className={m.table}>
              <thead>
                <tr><th scope="col">Thing</th><th scope="col">Category</th><th scope="col">Items</th><th scope="col">Links</th></tr>
              </thead>
              <tbody>
                {shown.map((id) => {
                  const t = model.byId.get(id)!;
                  return (
                    <tr key={id} aria-current={selected === id || undefined}>
                      <th scope="row">
                        <button type="button" className={m.thingLink} onClick={() => onSelect(id)}>{t.name}</button>
                      </th>
                      <td><Swatch category={t.category} /> {ONE[t.category]}</td>
                      <td className={m.num}>{t.items.length}</td>
                      <td className={m.num}>{model.linksOf.get(id)!.length}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </section>
        );
      })}
    </div>
  );
}

function Swatch({ category }: { category: Category }) {
  return <span className={m.swatch} style={{ background: COLOR[category] }} aria-hidden />;
}
