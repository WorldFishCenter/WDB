"use client";

import Link from "next/link";
import { useRef, useState } from "react";
import { Empty, Loading, Page, Problem } from "@/components/page/Page";
import { Icon } from "@/components/Icon";
import { itemName, originalHref, STATE_LABEL, when, type ItemType } from "@/lib/items";
import { SINCE_LABEL, type Since } from "@/lib/review";
import { BROWSE, libraryQuery, type Browse, type Choice, type Listed } from "@/lib/search";
import { FindAndSort, Pager, useListing } from "./ListControls";
import s from "@/components/ingestion/ingest.module.scss";
import x from "./items.module.scss";

const things = (n: number) => `${n} ${n === 1 ? "thing" : "things"}`;

/** Every item the reader may see, the organisation's and their own: searched, filtered and sorted by the server. */
export function Library({ start }: { start: Partial<Browse> }) {
  const [b, setB] = useState<Browse>({ ...BROWSE, ...start });
  const { listing, pending, error } = useListing(libraryQuery, b);
  const top = useRef<HTMLDivElement>(null);
  const set = (f: Partial<Browse>) => setB({ ...b, offset: 0, ...f });
  const filtered = b.q.trim() || b.type || b.place || b.owner || b.since !== "any";

  return (
    <Page width="wide" title="Library"
      lead="Every item you may see: the organisation’s and your own. Search them, narrow them down, open one.">
      <div ref={top} className={x.filters} role="search" aria-label="Find items">
        <FindAndSort id="library-q" label="A title, summary, or a thing it names" b={b} onChange={set} />
        <Pick label="Type" any="All types" value={b.type} choices={listing?.facets.types}
          onChange={(v) => set({ type: v as ItemType | "" })} />
        <Pick label="Place" any="Anywhere" value={b.place} choices={listing?.facets.places} onChange={(v) => set({ place: v })} />
        <Pick label="Added by" any="Anyone" value={b.owner} choices={listing?.facets.owners} onChange={(v) => set({ owner: v })} />
        <label>
          Added
          <select className={x.filterSelect} value={b.since} onChange={(e) => set({ since: e.target.value as Since })}>
            {(Object.keys(SINCE_LABEL) as Since[]).map((k) => <option key={k} value={k}>{SINCE_LABEL[k]}</option>)}
          </select>
        </label>
      </div>

      {error && <Problem title={listing ? "The list could not refresh" : "The Library cannot be loaded"}>{error}</Problem>}
      {listing === null ? (
        !error && <Loading />
      ) : listing.total === 0 ? (
        filtered ? (
          <Empty title="No item matches"
            action={<button type="button" className={s.btn} onClick={() => setB(BROWSE)}>Clear the search and filters</button>}>
            Try fewer words, or another filter.
          </Empty>
        ) : (
          <Empty title="Nothing to read yet" action={<Link href="/add" className={s.btn}>Add an item</Link>}>
            Items appear here once WDB has read them: the organisation’s, and your own.
          </Empty>
        )
      ) : (
        <>
          <p className={x.listHint} role="status">
            {pending && !error ? "Searching…" : `${listing.total} ${listing.total === 1 ? "item" : "items"}`}
            {filtered && (
              <>
                {" "}
                <button type="button" className={s.textBtn} onClick={() => setB(BROWSE)}>Clear the search and filters</button>
              </>
            )}
          </p>
          <ul className={`${x.queue} ${pending ? x.pending : ""}`} aria-label="Items" aria-busy={pending}>
            {listing.items.map((r) => <LibraryRow key={r.id} row={r} />)}
          </ul>
          <Pager offset={b.offset} total={listing.total} onPage={(offset) => {
            setB({ ...b, offset });
            top.current?.scrollIntoView({ block: "start" });
          }} />
        </>
      )}
    </Page>
  );
}

/** A filter whose choices are what the reader's items hold, each with how many. */
function Pick({ label, any, value, choices, onChange }: {
  label: string;
  any: string;
  value: string;
  choices?: Choice[];
  onChange: (v: string) => void;
}) {
  return (
    <label>
      {label}
      <select className={x.filterSelect} value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">{any}</option>
        {choices?.map((c) => <option key={c.value} value={c.value}>{c.label} ({c.n})</option>)}
      </select>
    </label>
  );
}

/** An item: its name, what WDB made of it, where it is about, who added it and when, how connected. */
function LibraryRow({ row }: { row: Listed }) {
  return (
    <li className={x.linkRow}>
      <div className={x.queueBody}>
        <Link href={`/items/${row.id}`} className={x.queueName}>{itemName(row)}</Link>
        {row.summary && <p className={x.preview}>{row.summary}</p>}
        <p className={x.queueMeta}>
          {row.places.length > 0 && <span>{row.places.join(", ")}</span>}
          <span>by {row.owner_name || row.owner}</span>
          <span>added <time dateTime={row.history[0].at}>{when(row.history[0].at)}</time></span>
          <span>names {things(row.connections)}</span>
          {row.visibility !== "org" && <span className={x.tag}>{STATE_LABEL[row.state]}</span>}
        </p>
      </div>
      <span className={x.rowEnd}>
        {row.can.download && (
          <a href={originalHref(row)} className={x.original}
            aria-label={`${row.url ? "Open the source of" : "Download the original of"} ${itemName(row)}`}
            title={row.url ? "Open the source" : "Download original"}>
            <Icon name={row.url ? "external" : "download"} />
          </a>
        )}
        <span className={x.typeText}>{row.type}</span>
      </span>
    </li>
  );
}
