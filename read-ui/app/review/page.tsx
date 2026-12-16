"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Header } from "@/components/Header";
import { itemName, reviewQueue, when, type Item } from "@/lib/items";
import s from "@/components/ingestion/ingest.module.scss";
import x from "@/components/items/items.module.scss";

/** The admin queue: items shared with the organisation, oldest first. */
export default function ReviewPage() {
  const [items, setItems] = useState<Item[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    reviewQueue().then(setItems, (e: Error) => setError(e.message));
  }, []);

  return (
    <>
      <Header />
      <main className={`${s.page} ${x.narrow}`}>
        <h1 className={s.title}>Review</h1>
        <p className={s.lead}>
          Items people have shared with the organisation. Open one to read its summary and the links WDB
          found, remove wrong links or matches, then approve it or return it with a reason.
        </p>
        {error && (
          <div className={`${s.notice} ${s.noticeDanger} ${s.noticeAfter}`} role="alert">
            <strong>The queue cannot be loaded</strong>
            <p>{error}</p>
          </div>
        )}
        <section className={x.section}>
          {items === null ? (
            !error && <p className={s.columnEmpty}>Loading…</p>
          ) : items.length === 0 ? (
            <p className={s.columnEmpty}>Nothing to review.</p>
          ) : (
            <ul className={x.rows}>
              {items.map((i) => (
                <li key={i.id}>
                  <span className={x.grow}>
                    <Link href={`/items/${i.id}`}>{itemName(i)}</Link>
                  </span>
                  {i.kind && <span className={x.meta}>{i.kind}</span>}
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
