"use client";

import { useCallback, useEffect, useState } from "react";
import { SORT_LABEL, PAGE_SIZE, type Browse, type Listing, type Sort } from "@/lib/search";
import s from "@/components/ingestion/ingest.module.scss";
import x from "./items.module.scss";

/**
 * One page of a list as `b` asks, loaded a moment after the last change (so typing sends one
 * request), a late reply to an older ask never replacing a newer one. `pending` while the page shown
 * answers an earlier ask; `reload` asks again.
 */
export function useListing(load: (b: Browse) => Promise<Listing>, b: Browse) {
  const [shown, setShown] = useState<{ b: Browse; listing: Listing } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [asked, setAsked] = useState(0);
  useEffect(() => {
    let live = true;
    const timer = setTimeout(() => load(b).then(
      (listing) => { if (live) { setShown({ b, listing }); setError(null); } },
      (e: Error) => { if (live) setError(e.message); },
    ), 200);
    return () => { live = false; clearTimeout(timer); };
  }, [load, b, asked]);
  const reload = useCallback(() => setAsked((n) => n + 1), []);
  return { listing: shown?.listing ?? null, pending: shown?.b !== b, error, reload };
}

/** The words to look for, and the order. */
export function FindAndSort({ id, label, b, onChange }: {
  id: string;
  label: string;
  b: Browse;
  onChange: (f: Partial<Browse>) => void;
}) {
  return (
    <>
      <label className={x.find} htmlFor={id}>
        Search
        <input id={id} type="search" className={`${s.field} ${s.fieldSans}`} value={b.q} placeholder={label}
          onChange={(e) => onChange({ q: e.target.value })} />
      </label>
      <label>
        Sort
        <select className={x.filterSelect} value={b.sort} onChange={(e) => onChange({ sort: e.target.value as Sort })}>
          {(Object.keys(SORT_LABEL) as Sort[]).map((k) => <option key={k} value={k}>{SORT_LABEL[k]}</option>)}
        </select>
      </label>
    </>
  );
}

/** Where this page sits in the list, and the way to the pages before and after it. */
export function Pager({ offset, total, onPage }: { offset: number; total: number; onPage: (offset: number) => void }) {
  if (total <= PAGE_SIZE) return null;
  return (
    <nav className={x.pager} aria-label="Pages">
      <span className={x.meta}>{offset + 1}–{Math.min(offset + PAGE_SIZE, total)} of {total}</span>
      <button type="button" className={`${s.btn} ${s.small}`} disabled={offset === 0}
        onClick={() => onPage(Math.max(0, offset - PAGE_SIZE))}>
        Previous
      </button>
      <button type="button" className={`${s.btn} ${s.small}`} disabled={offset + PAGE_SIZE >= total}
        onClick={() => onPage(offset + PAGE_SIZE)}>
        Next
      </button>
    </nav>
  );
}
