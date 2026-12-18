"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Header } from "@/components/Header";
import { LabelPicker } from "@/components/items/LabelPicker";
import { editItem, itemName, reviewQueue, when, type Label, type Row } from "@/lib/items";
import s from "@/components/ingestion/ingest.module.scss";
import x from "@/components/items/items.module.scss";

/** The admin queue: items shared with the organisation, oldest first. */
export default function ReviewPage() {
  const [items, setItems] = useState<Row[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    reviewQueue().then(setItems, (e: Error) => setError(e.message));
  }, []);

  async function relabel(id: string, label: Label) {
    setBusy(true);
    setError(null);
    try {
      await editItem(id, { label });
      setItems(await reviewQueue());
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
            <p className={s.columnEmpty}>Nothing to review. Items people share with the organisation appear here.</p>
          ) : (
            <ul className={x.rows}>
              {items.map((i) => (
                <li key={i.id}>
                  <span className={x.grow}>
                    <Link href={`/items/${i.id}`}>{itemName(i)}</Link>
                  </span>
                  <LabelPicker item={i} canEdit={i.can.edit} busy={busy} onSave={(l) => relabel(i.id, l)} />
                  <span className={x.meta}>by {i.owner_name || i.owner}</span>
                  <span className={x.meta}>shared {when(i.history[i.history.length - 1].at)}</span>
                </li>
              ))}
            </ul>
          )}
        </section>
      </main>
    </>
  );
}
