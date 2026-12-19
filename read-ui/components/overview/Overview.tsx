"use client";

import Link from "next/link";
import { useEffect, useState, type ReactNode } from "react";
import { Empty, Loading, Page, Problem, Section } from "@/components/page/Page";
import { call, lastSeen, TYPES, type ItemType } from "@/lib/items";
import { analyse, count, type MapData, type MapModel } from "@/lib/mapData";
import { FILTERS, overview, params, ranked, thin, timeline, type Counts, type Filters, type Period } from "@/lib/overview";
import { SINCE_LABEL, type Since } from "@/lib/review";
import type { Choice } from "@/lib/search";
import s from "@/components/ingestion/ingest.module.scss";
import x from "@/components/items/items.module.scss";
import o from "./overview.module.scss";

/** Bars a chart draws; the table under it lists every row. */
const TOP = 12;

const onMap = (id: string) => `/map?thing=${encodeURIComponent(id)}`;

/**
 * The Overview (T30): what the knowledge base the reader may see holds, by type, place, topic and
 * when it was added, and where it is thin. Every bar opens the Library or the Map on what it counts.
 */
export function Overview() {
  const [f, setF] = useState<Filters>(FILTERS);
  const [shown, setShown] = useState<{ f: Filters; counts: Counts } | null>(() => {
    const counts = lastSeen<Counts>(`/overview${params(FILTERS)}`);
    return counts ? { f, counts } : null;
  });
  const [error, setError] = useState<string | null>(null);
  const [map, setMap] = useState<MapModel | null>(() => {
    const data = lastSeen<MapData>("/graph");
    return data ? analyse(data) : null;
  });
  const [mapError, setMapError] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    overview(f).then(
      (counts) => { if (live) { setShown({ f, counts }); setError(null); } },
      (e: Error) => { if (live) setError(e.message); },
    );
    return () => { live = false; };
  }, [f]);
  useEffect(() => {
    call<MapData>("/graph").then((d) => setMap(analyse(d)), (e: Error) => setMapError(e.message));
  }, []);

  const counts = shown?.counts ?? null;
  const pending = shown !== null && shown.f !== f;
  const filtered = f.type !== "" || f.since !== "any";
  const when = timeline(counts?.added ?? []);
  const library = (more: Partial<Filters> & { place?: string } = {}) => `/library${params({ ...f, ...more })}`;

  return (
    <Page width="wide" title="Overview"
      lead="What the knowledge base holds, and where it is thin: counted from the items you may see, the organisation’s and your own.">
      <div className={x.filters} role="search" aria-label="Count only">
        <label>
          Type
          <select className={x.filterSelect} value={f.type} onChange={(e) => setF({ ...f, type: e.target.value as ItemType | "" })}>
            <option value="">All types</option>
            {TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
          </select>
        </label>
        <label>
          Added
          <select className={x.filterSelect} value={f.since} onChange={(e) => setF({ ...f, since: e.target.value as Since })}>
            {(Object.keys(SINCE_LABEL) as Since[]).map((k) => <option key={k} value={k}>{SINCE_LABEL[k]}</option>)}
          </select>
        </label>
      </div>

      {error && <Problem title={counts ? "The counts could not refresh" : "The Overview cannot be loaded"}>{error}</Problem>}
      {counts === null ? (
        !error && <Loading />
      ) : counts.total === 0 ? (
        filtered ? (
          <Empty title="No item matches"
            action={<button type="button" className={s.btn} onClick={() => setF(FILTERS)}>Clear the filters</button>}>
            Try another type, or any time.
          </Empty>
        ) : (
          <Empty title="Nothing to count yet" action={<Link href="/add" className={s.btn}>Add an item</Link>}>
            Items are counted here once WDB has read them: the organisation’s, and your own.
          </Empty>
        )
      ) : (
        <div className={pending ? x.pending : ""} aria-busy={pending}>
          <p className={x.listHint} role="status">
            {pending ? "Counting…" : count(counts.total, "item")}
            {filtered && (
              <>
                {" "}
                <button type="button" className={s.textBtn} onClick={() => setF(FILTERS)}>Clear the filters</button>
              </>
            )}
          </p>

          <Section title="By type" id="ov-type">
            <Chart name="Type" rows={ranked(counts.types)} href={(c) => library({ type: c.value as ItemType })}
              caption={lead(ranked(counts.types), "type", "types")}
              more={<Link href={library()}>Open these {count(counts.total, "item")} in the Library</Link>} />
          </Section>

          <Section title="By country or place" id="ov-place" hint="An item counts once for each place it names.">
            <Chart name="Place" rows={ranked(counts.places)} href={(c) => library({ place: c.value })}
              caption={lead(ranked(counts.places), "place", "places")} />
          </Section>

          <Section title="By topic" id="ov-topic" hint="An item counts once for each topic it names. A bar opens the topic on the Map.">
            <Chart name="Topic" rows={ranked(counts.topics)} href={(c) => onMap(c.value)}
              caption={lead(ranked(counts.topics), "topic", "topics")} />
          </Section>

          <Section title="When they were added" id="ov-added">
            <Chart name={PER[when.per]} rows={when.rows} all caption={added(when, counts.total)}
              more={<Link href={library()}>Open them in the Library, newest first</Link>} />
          </Section>

          <Section title="Where it is thin" id="ov-thin"
            hint="What rests on one or two items, and things no link joins to another: where more would help.">
            <div className={o.thin}>
              <Thin what="topics rest on one or two items" none="Every topic rests on three items or more." rows={thin(counts.topics)} href={(c) => onMap(c.value)} />
              <Thin what="countries or places rest on one or two items" none="Every place rests on three items or more." rows={thin(counts.places)} href={(c) => library({ place: c.value })} />
              {mapError ? (
                <Problem title="The Map’s clusters cannot be loaded">{mapError}</Problem>
              ) : map === null ? (
                <Loading>Reading the Map…</Loading>
              ) : (
                <>
                  <Thin what="clusters on the Map rest on one or two items" none="Every cluster on the Map rests on three items or more." note="Across everything you may see, as on the Map."
                    rows={map.clusters.filter((c) => c.thin).map((c) => ({ value: c.lead, label: c.name, n: c.items.length }))}
                    href={(c) => onMap(c.value)} />
                  <Thin what="things are linked to no other thing" none="Every thing is linked to another." note="Across everything you may see, as on the Map."
                    rows={map.isolated.map((id) => ({ value: id, label: map.byId.get(id)!.name, n: map.byId.get(id)!.items.length }))}
                    href={(c) => onMap(c.value)} />
                </>
              )}
            </div>
          </Section>
        </div>
      )}
    </Page>
  );
}

/** A caption that says the chart's values in words: how many, and which leads. */
function lead(rows: Choice[], one: string, many: string): string {
  if (!rows.length) return `No ${one} named yet.`;
  const [top] = rows;
  if (rows.length === 1) return `1 ${one}: ${top.label}, with ${count(top.n, "item")}.`;
  const tied = rows.filter((r) => r.n === top.n).length;
  return `${count(rows.length, one, many)}. ${tied > 1 ? `${tied} share the most` : `The most: ${top.label}`}, with ${count(top.n, "item")}.`;
}

const PER: Record<Period, string> = { week: "Week", month: "Month", year: "Year" };

function added({ per, rows }: { per: Period; rows: Choice[] }, total: number): string {
  if (rows.length === 1) return `All ${count(total, "item")} were added in ${rows[0].label}.`;
  const top = rows.reduce((a, b) => (b.n > a.n ? b : a), rows[0]);
  return `${count(total, "item")} over ${count(rows.length, per)}; the most in ${top.label}, with ${count(top.n, "item")}.`;
}

/**
 * One count per row as a horizontal bar, its value at the tip; the first `TOP` rows (or `all`), and
 * every row in the table beneath. With `href`, each bar opens what it counts. A single row draws no
 * bar: its caption and table say it all.
 */
function Chart({ name, rows, caption, href, all = false, more }: {
  name: string;
  rows: Choice[];
  caption: string;
  href?: (c: Choice) => string;
  all?: boolean;
  more?: ReactNode;
}) {
  const bars = all ? rows : rows.slice(0, TOP);
  const max = Math.max(1, ...rows.map((r) => r.n));
  return (
    <figure className={o.figure}>
      <figcaption className={o.caption}>
        {caption}
        {bars.length < rows.length && ` The ${bars.length} largest are drawn; the table lists all ${rows.length}.`}
      </figcaption>
      {bars.length > 1 && (
        <ol className={o.bars}>
          {bars.map((r) => {
            const body = (
              <>
                <span className={o.label}>{r.label}</span>
                <span className={o.track}>
                  <span className={o.bar} style={{ width: `calc((100% - 3.5rem) * ${r.n / max})` }} />
                  <span className={o.value}>{r.n}</span>
                </span>
              </>
            );
            return (
              <li key={r.value}>
                {href ? (
                  <Link href={href(r)} className={o.row} aria-label={`${r.label}: ${count(r.n, "item")}`}>{body}</Link>
                ) : (
                  <div className={o.row}>{body}</div>
                )}
              </li>
            );
          })}
        </ol>
      )}
      {rows.length > 0 && (
        <details className={o.table}>
          <summary>Show as a table</summary>
          <table>
            <thead><tr><th scope="col">{name}</th><th scope="col">Items</th></tr></thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.value}>
                  <th scope="row">{href ? <Link href={href(r)}>{r.label}</Link> : r.label}</th>
                  <td>{r.n}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      )}
      {more && <p className={o.more}>{more}</p>}
    </figure>
  );
}

/** A thin part of the knowledge base: how many, then each by name, folded until asked for. */
function Thin({ what, none, rows, href, note }: {
  what: string;
  none: string;
  rows: Choice[];
  href: (c: Choice) => string;
  note?: string;
}) {
  if (!rows.length) return <p className={o.none}>{none}</p>;
  return (
    <details className={o.group}>
      <summary><strong>{rows.length}</strong> {what}</summary>
      {note && <p className={o.note}>{note}</p>}
      <ul className={o.names}>
        {rows.map((r) => (
          <li key={r.value}><Link href={href(r)}>{r.label}</Link> <span>{count(r.n, "item")}</span></li>
        ))}
      </ul>
    </details>
  );
}
