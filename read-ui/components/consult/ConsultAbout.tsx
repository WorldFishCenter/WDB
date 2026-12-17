"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { startConsult } from "@/lib/consult";
import s from "@/components/ingestion/ingest.module.scss";
import x from "@/components/items/items.module.scss";

/** On an idea's page: open a consultation on it (architecture §7.1). */
export function ConsultAbout({ id }: { id: string }) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function start() {
    setBusy(true);
    setError(null);
    try {
      router.push(`/consult/${(await startConsult({ item: id })).id}`);
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  }

  return (
    <section className={x.section} aria-labelledby="consult">
      <h2 id="consult">Consult about this idea</h2>
      <p>
        Talk it through with the knowledge base: what was done before, who worked on it, what data exists and
        what is missing, each fact cited. Only you see the conversation; the idea stays as private as it is.
      </p>
      {error && (
        <div className={`${s.notice} ${s.noticeDanger} ${s.noticeAfter}`} role="alert">
          <strong>The conversation didn’t start</strong>
          <p>{error}</p>
        </div>
      )}
      <div className={x.actions}>
        <button type="button" className={`${s.btn} ${s.primary}`} disabled={busy} onClick={start}>
          {busy ? "Reading it…" : "Consult about this"}
        </button>
        {busy && (
          <span className={x.meta} role="status">
            This can take a minute or two.
          </span>
        )}
      </div>
    </section>
  );
}
