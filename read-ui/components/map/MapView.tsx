"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import { cleanQuote } from "@/lib/answerFormat";
import {
  analyse, CATEGORIES, CATEGORY_COLOR, CATEGORY_SINGULAR, count, graphQuery, neighbourhood, search,
  type Category, type MapData, type MapLink, type MapModel,
} from "@/lib/mapData";
import { buildMapGraph, findShortestPath, type BuiltMapGraph, type MapFocus } from "@/lib/mapLayout";
import { Icon } from "../Icon";
import m from "./map.module.scss";

const SigmaCanvas = dynamic(
  () => import("./SigmaCanvas").then((mod) => mod.SigmaCanvas),
  { ssr: false, loading: () => <div className={m.notice}>Drawing the map…</div> },
);

const SHOWN = 8; // rows of a long panel list before "Show all"

type Focus = MapFocus;

/** The whole knowledge base a reader may see, as clusters of things, with a list of the same data. */
export function MapView({ thing: asked, item: askedItem }: { thing?: string; item?: string }) {
  const [data, setData] = useState<MapData | null>(() => graphQuery().peek() ?? null);
  const [error, setError] = useState<string | null>(null);
  const [view, setView] = useState<"map" | "list">("map");
  const [focus, setFocus] = useState<Focus>(null);
  const [depth, setDepth] = useState<1 | 2>(1);
  const [hidden, setHidden] = useState<Set<Category>>(new Set());
  const [showUnlinked, setShowUnlinked] = useState(false);

  useEffect(() => {
    graphQuery().fetch().then(setData, (e: Error) => setError(e.message));
  }, []);
  const model = useMemo(() => (data ? analyse(data) : null), [data]);
  const built = useMemo(() => (data && model ? buildMapGraph(model, data) : null), [data, model]);

  const thingFocus = focus && "thing" in focus ? focus : null;
  const focusedItem = focus && "item" in focus ? focus.item : null;
  const focusedEdge = focus && "edge" in focus ? focus.edge : null;
  const focusedPath = focus && "path" in focus ? focus.path : null;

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
  if (!data || !model || !built) return <div className={m.notice}>Drawing the map…</div>;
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
          <SigmaCanvas
            model={model}
            data={data}
            focus={focus}
            depth={depth}
            hidden={hidden}
            showUnlinked={showUnlinked}
            onToggleUnlinked={() => setShowUnlinked((v) => !v)}
            onFocus={setFocus}
          />
        ) : (
          <ListView
            model={model}
            data={data}
            hidden={hidden}
            selected={thingFocus?.thing ?? null}
            onSelect={(t) => setFocus({ thing: t })}
          />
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
        {thingFocus ? (
          <ThingPanel
            model={model}
            data={data}
            id={thingFocus.thing}
            ego={Boolean(thingFocus.ego)}
            onToggleEgo={() => setFocus({ thing: thingFocus.thing, ego: !thingFocus.ego })}
            depth={depth}
            setDepth={setDepth}
            onSelect={(t) => setFocus({ thing: t, ego: thingFocus.ego })}
            onFindPath={() => setFocus({ path: { from: thingFocus.thing, to: null } })}
            onBack={() => setFocus(null)}
          />
        ) : focusedItem ? (
          <ItemPanel
            model={model}
            data={data}
            id={focusedItem}
            onSelect={(t) => setFocus({ thing: t })}
            onBack={() => setFocus(null)}
          />
        ) : focusedEdge ? (
          <LinkPanel
            model={model}
            data={data}
            built={built}
            edgeKey={focusedEdge}
            onSelect={(t) => setFocus({ thing: t })}
            onBack={() => setFocus(null)}
          />
        ) : focusedPath ? (
          <PathPanel
            model={model}
            data={data}
            built={built}
            hidden={hidden}
            fromId={focusedPath.from}
            toId={focusedPath.to}
            onChange={(next) => setFocus({ path: next })}
            onSelect={(t) => setFocus({ thing: t })}
            onBack={() => setFocus(null)}
          />
        ) : (
          <Overview
            model={model}
            data={data}
            hidden={hidden}
            setHidden={setHidden}
            focus={focus}
            onFocus={setFocus}
            onOpenPath={() => setFocus({ path: { from: "", to: null } })}
          />
        )}
      </aside>
    </div>
  );
}

// ---------------------------------------------------------------- search
function Search({
  model,
  onPick,
  placeholder = "Find a thing",
  ariaLabel = "Find a thing on the map",
}: {
  model: MapModel;
  onPick: (id: string) => void;
  placeholder?: string;
  ariaLabel?: string;
}) {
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
      <input
        type="search"
        value={q}
        placeholder={placeholder}
        aria-label={ariaLabel}
        onChange={(e) => {
          setQ(e.target.value);
          setOpen(true);
        }}
        onKeyDown={(e) => {
          if (e.key === "Enter" && hits[0]) pick(hits[0].id);
          if (e.key === "Escape") setOpen(false);
        }}
      />
      {open && q.trim() && (
        <ul className={m.results} aria-label="Matching things">
          {hits.length ? hits.map((t) => (
            <li key={t.id}>
              <button type="button" onClick={() => pick(t.id)}>
                <Swatch category={t.category} /> <span>{t.name}</span>
                <span className={m.muted}>{CATEGORY_SINGULAR[t.category]}</span>
              </button>
            </li>
          )) : <li className={m.none}>No thing on the map is called that.</li>}
        </ul>
      )}
    </div>
  );
}

// ---------------------------------------------------------------- the panel, nothing selected
function Overview({
  model,
  data,
  hidden,
  setHidden,
  focus,
  onFocus,
  onOpenPath,
}: {
  model: MapModel;
  data: MapData;
  hidden: Set<Category>;
  setHidden: (h: Set<Category>) => void;
  focus: Focus;
  onFocus: (f: Focus) => void;
  onOpenPath: () => void;
}) {
  const counts = new Map<Category, number>();
  data.things.forEach((t) => counts.set(t.category, (counts.get(t.category) || 0) + 1));
  const cluster = focus && "cluster" in focus ? focus.cluster : null;
  const thin = model.clusters.filter((c) => c.thin);
  const shown = (id: string) => !hidden.has(model.byId.get(id)!.category);
  const name = (id: string) => model.byId.get(id)!.name;
  const title = (id: string) => data.items[id]?.title || "Untitled";

  const presentCategories = CATEGORIES.filter((c) => counts.get(c.id));
  const allHidden = presentCategories.length > 0 && presentCategories.every((c) => hidden.has(c.id));
  const someHidden = presentCategories.some((c) => hidden.has(c.id));

  const toggle = (c: Category) => {
    const next = new Set(hidden);
    if (next.has(c)) next.delete(c);
    else next.add(c);
    setHidden(next);
  };

  return (
    <div className={m.sections}>
      {data.links.length > 0 && (
        <section aria-labelledby="map-path-entry">
          <button type="button" id="map-path-entry" className={m.pathTrigger} onClick={onOpenPath}>
            <span>Find how two things connect</span>
            <span className={m.muted}>Shortest path →</span>
          </button>
        </section>
      )}

      <section aria-labelledby="map-categories">
        <div className={m.sectionHead}>
          <h2 id="map-categories" className={m.h2}>Things by category</h2>
          {presentCategories.length > 0 && (
            <div className={m.sectionActions}>
              {someHidden && (
                <button type="button" className={m.headAction} onClick={() => setHidden(new Set())}>
                  Select all
                </button>
              )}
              {someHidden && !allHidden && <span className={m.muted} aria-hidden>·</span>}
              {!allHidden && (
                <button
                  type="button"
                  className={m.headAction}
                  onClick={() => setHidden(new Set(presentCategories.map((c) => c.id)))}
                >
                  Clear all
                </button>
              )}
            </div>
          )}
        </div>
        <ul className={m.cats}>
          {presentCategories.map((c) => (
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

// ---------------------------------------------------------------- the panel, one clicked link/edge
function LinkPanel({
  model,
  data,
  built,
  edgeKey,
  onSelect,
  onBack,
}: {
  model: MapModel;
  data: MapData;
  built: BuiltMapGraph;
  edgeKey: string;
  onSelect: (id: string) => void;
  onBack: () => void;
}) {
  const pair = built.pairs.get(edgeKey);
  const ref = useRef<HTMLHeadingElement>(null);
  useEffect(() => ref.current?.focus(), [edgeKey]);

  if (!pair) {
    return (
      <div className={m.sections}>
        <button type="button" className={m.linkBtn} onClick={onBack}>Back to the whole map</button>
        <p className={m.empty}>This link is no longer on the map.</p>
      </div>
    );
  }

  const s = model.byId.get(pair.source)!;
  const t = model.byId.get(pair.target)!;

  return (
    <div className={m.sections}>
      <button type="button" className={m.linkBtn} onClick={onBack}>Back to the whole map</button>
      <header className={m.thingHead}>
        <h2 ref={ref} tabIndex={-1} className={m.thingName}>
          {s.name} &amp; {t.name}
        </h2>
        <p className={m.muted}>
          {count(pair.links.length, "recorded link")} between these two things
          {pair.inferred && " (inferred)"}
        </p>
        <div className={m.actionRow}>
          <button type="button" className={m.secondaryBtn} onClick={() => onSelect(s.id)}>
            <Swatch category={s.category} /> {s.name}
          </button>
          <button type="button" className={m.secondaryBtn} onClick={() => onSelect(t.id)}>
            <Swatch category={t.category} /> {t.name}
          </button>
        </div>
      </header>

      <section aria-labelledby="map-edge-evidence">
        <h3 id="map-edge-evidence" className={m.h2}>Evidence</h3>
        <Rows
          items={pair.links}
          className={m.links}
          render={(l) => <LinkRow link={l} self={pair.source} model={model} data={data} onSelect={onSelect} />}
        />
      </section>
    </div>
  );
}

// ---------------------------------------------------------------- the panel, shortest path finder
function PathPanel({
  model,
  data,
  built,
  hidden,
  fromId,
  toId,
  onChange,
  onSelect,
  onBack,
}: {
  model: MapModel;
  data: MapData;
  built: BuiltMapGraph;
  hidden: Set<Category>;
  fromId: string;
  toId: string | null;
  onChange: (next: { from: string; to: string | null }) => void;
  onSelect: (id: string) => void;
  onBack: () => void;
}) {
  const ref = useRef<HTMLHeadingElement>(null);
  useEffect(() => ref.current?.focus(), []);

  const fromThing = fromId ? model.byId.get(fromId) : null;
  const toThing = toId ? model.byId.get(toId) : null;
  const path = useMemo(
    () => (fromId && toId ? findShortestPath(built, fromId, toId, hidden) : null),
    [built, fromId, toId, hidden],
  );

  return (
    <div className={m.sections}>
      <button type="button" className={m.linkBtn} onClick={onBack}>Back to the whole map</button>
      <header className={m.thingHead}>
        <h2 ref={ref} tabIndex={-1} className={m.thingName}>Find how two things connect</h2>
        <p className={m.note}>
          Pick two things to trace the shortest chain of recorded links between them.
        </p>
      </header>

      <div className={m.pathPickers}>
        <div className={m.pathField}>
          <span className={m.pathLabel}>From</span>
          {fromThing ? (
            <div className={m.pickedChip}>
              <button type="button" className={m.thingLink} onClick={() => onSelect(fromThing.id)}>
                <Swatch category={fromThing.category} /> {fromThing.name}
              </button>
              <button
                type="button"
                className={m.clearChip}
                aria-label="Clear starting thing"
                onClick={() => onChange({ from: "", to: toId })}
              >
                ×
              </button>
            </div>
          ) : (
            <Search
              model={model}
              placeholder="Choose first thing…"
              ariaLabel="Choose starting thing"
              onPick={(id) => onChange({ from: id, to: toId })}
            />
          )}
        </div>

        <div className={m.pathField}>
          <span className={m.pathLabel}>To</span>
          {toThing ? (
            <div className={m.pickedChip}>
              <button type="button" className={m.thingLink} onClick={() => onSelect(toThing.id)}>
                <Swatch category={toThing.category} /> {toThing.name}
              </button>
              <button
                type="button"
                className={m.clearChip}
                aria-label="Clear target thing"
                onClick={() => onChange({ from: fromId, to: null })}
              >
                ×
              </button>
            </div>
          ) : (
            <Search
              model={model}
              placeholder="Choose second thing…"
              ariaLabel="Choose destination thing"
              onPick={(id) => onChange({ from: fromId, to: id })}
            />
          )}
        </div>
      </div>

      {fromThing && toThing && fromThing.id === toThing.id && (
        <p className={m.empty}>Choose two different things to trace a path between them.</p>
      )}

      {fromThing && toThing && fromThing.id !== toThing.id && !path && (
        <p className={m.empty}>
          No recorded path connects <strong>{fromThing.name}</strong> and{" "}
          <strong>{toThing.name}</strong> in the knowledge base.
        </p>
      )}

      {path && (
        <section aria-labelledby="map-path-steps">
          <h3 id="map-path-steps" className={m.h2}>
            Connected in {count(path.steps.length, "step")}
          </h3>
          <ol className={m.pathSteps}>
            {path.steps.map((step, i) => {
              const primary = step.pair.links[0];
              return (
                <li key={`${step.from}-${step.to}-${i}`} className={m.pathStep}>
                  <LinkRow
                    link={primary}
                    self={step.from}
                    model={model}
                    data={data}
                    onSelect={onSelect}
                  />
                  {step.pair.links.length > 1 && (
                    <p className={m.muted}>
                      +{count(step.pair.links.length - 1, "more link")} between these two
                    </p>
                  )}
                </li>
              );
            })}
          </ol>
        </section>
      )}
    </div>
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
              <span className={m.muted}>{CATEGORY_SINGULAR[t.category]}</span>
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
function ThingPanel({
  model,
  data,
  id,
  ego,
  onToggleEgo,
  depth,
  setDepth,
  onSelect,
  onFindPath,
  onBack,
}: {
  model: MapModel;
  data: MapData;
  id: string;
  ego: boolean;
  onToggleEgo: () => void;
  depth: 1 | 2;
  setDepth: (d: 1 | 2) => void;
  onSelect: (id: string) => void;
  onFindPath: () => void;
  onBack: () => void;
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
          <Swatch category={t.category} /> {CATEGORY_SINGULAR[t.category]}{t.visibility === "private" && ", only you can see it"}
        </p>
        {t.aliases.length > 0 && <p className={m.muted}>Also called {t.aliases.join(", ")}</p>}
        {t.description && <p className={m.desc}>{t.description}</p>}
        <p className={m.muted}>
          Mentioned in {count(t.items.length, "item")} · {count(links.length, "link")}
          {c !== undefined && <> · in the cluster {model.clusters[c].name}</>}
        </p>
        {links.length > 0 && (
          <div className={m.actionPair}>
            <button
              type="button"
              className={`${m.secondaryBtn} ${ego ? m.secondaryBtnOn : ""}`}
              aria-pressed={ego}
              title="Arrange just this thing and its connections in a radial focus view"
              onClick={onToggleEgo}
            >
              {ego ? "Full map" : "Focus view"}
            </button>
            <button type="button" className={m.secondaryBtn} onClick={onFindPath}>
              Find connection
            </button>
          </div>
        )}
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
                      <td><Swatch category={t.category} /> {CATEGORY_SINGULAR[t.category]}</td>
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
  return <span className={m.swatch} style={{ background: CATEGORY_COLOR[category] }} aria-hidden />;
}
