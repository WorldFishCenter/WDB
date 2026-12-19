"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Header } from "@/components/Header";
import { BrandMark } from "@/components/BrandMark";
import { TypePicker } from "@/components/items/TypePicker";
import { editItem, itemName, requeueStuck, reviewQueue, when, type ItemType, type Row } from "@/lib/items";
import s from "@/components/ingestion/ingest.module.scss";
import x from "@/components/items/items.module.scss";

/** The admin queue: items shared with the organisation, oldest first; then the deleted ones. */
export default function ReviewPage() {
  const [items, setItems] = useState<Row[] | null>(null);
  const [deleted, setDeleted] = useState<Row[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [requeued, setRequeued] = useState<number | null>(null);

  useEffect(() => {
    reviewQueue().then(setItems, (e: Error) => setError(e.message));
    reviewQueue("deleted").then(setDeleted, (e: Error) => setError(e.message));
  }, []);

  async function retype(id: string, type: ItemType) {
    setBusy(true);
    setError(null);
    try {
      await editItem(id, { type });
      setItems(await reviewQueue());
    } catch (e) {
      setError((e as Error).message);
    }
    setBusy(false);
  }

  async function requeue() {
    setBusy(true);
    setError(null);
    try {
      const { requeued } = await requeueStuck();
      setRequeued(requeued.length);
    } catch (e) {
      setError((e as Error).message);
    }
    setBusy(false);
  }

  return (
    <>
      <Header />
      <main className={`${s.page} ${x.narrow}`}>
        <h1 className={s.title}>Review</h1>
        <p className={s.lead}>Items shared with the organisation. Check each one, then approve or return it.</p>
        {error && (
          <div className={`${s.notice} ${s.noticeDanger} ${s.noticeAfter}`} role="alert">
            <strong>{items === null ? "The queue cannot be loaded" : "That didn’t go through"}</strong>
            <p>{error}</p>
          </div>
        )}
        <section className={x.section}>
          {items === null ? (
            !error && <p className={s.columnEmpty}>Loading…</p>
          ) : items.length === 0 ? (
            <p className={s.columnEmpty}>
              <BrandMark size={28} className={s.emptyMark} />
              Nothing to review. Items people share with the organisation appear here.
            </p>
          ) : (
            <ul className={`${x.rows} ${x.items}`}>
              {items.map((i) => (
                <li key={i.id}>
                  <span className={x.grow}>
                    <Link href={`/items/${i.id}`}>{itemName(i)}</Link>
                  </span>
                  <TypePicker item={i} canEdit={i.can.edit} busy={busy} onSave={(t) => retype(i.id, t)} />
                  <span className={x.meta}>by {i.owner_name || i.owner}</span>
                  <span className={x.meta}>shared {when(i.history[i.history.length - 1].at)}</span>
                </li>
              ))}
            </ul>
          )}
        </section>
        {deleted.length > 0 && (
          <section className={x.section} aria-labelledby="deleted">
            <h2 id="deleted">Deleted</h2>
            <p className={s.labelHint}>Out of answers and every list. Open one to restore it or erase it for good.</p>
            <ul className={`${x.rows} ${x.items}`}>
              {deleted.map((i) => {
                const gone = i.history[i.history.length - 1];
                return (
                  <li key={i.id}>
                    <span className={x.grow}>
                      <Link href={`/items/${i.id}`}>{itemName(i)}</Link>
                    </span>
                    <span className={x.meta}>by {i.owner_name || i.owner}</span>
                    <span className={x.meta}>deleted {when(gone.at)} by {gone.name || gone.actor}</span>
                  </li>
                );
              })}
            </ul>
          </section>
        )}
        <section className={x.section}>
          <button type="button" className={s.btn} disabled={busy} onClick={requeue}>
            Read again items stuck being read
          </button>
          <p className={s.labelHint} role="status">
            {requeued === null
              ? "For items left being read for over an hour, as when WDB’s AI service was down."
              : requeued === 0 ? "No item was stuck." : `${requeued} ${requeued === 1 ? "item is" : "items are"} being read again.`}
          </p>
        </section>
      </main>
    </>
  );
}
