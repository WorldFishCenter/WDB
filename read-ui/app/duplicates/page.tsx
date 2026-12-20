"use client";

import Link from "next/link";
import { useEffect, useState, useSyncExternalStore } from "react";
import { Empty, Loading, Page, Problem } from "@/components/page/Page";
import { duplicates, duplicatesQuery, mergeThings, undoMerge, type Duplicates } from "@/lib/admin";
import { itemName, STATE_LABEL, when, type Item, type Thing } from "@/lib/items";
import { getTasksSnapshot, runBackgroundTask, subscribeTasks } from "@/lib/tasksStore";
import s from "@/components/ingestion/ingest.module.scss";
import x from "@/components/items/items.module.scss";

type Tab = "things" | "items" | "merged";
const pct = (n: number) => `${Math.round(n * 100)}%`;

/**
 * Admin (T51): things and items that may be one, by name, meaning and wording. Nothing merges by
 * itself: the admin keeps one thing and the other's names, codes and connections move to it, which
 * Merged undoes. Items are never merged: a copy is deleted from its page.
 */
export default function DuplicatesPage() {
  const [found, setFound] = useState<Duplicates | null>(() => duplicatesQuery().peek() ?? null);
  const [tab, setTab] = useState<Tab>("things");
  const [localBusy, setLocalBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [outcome, setOutcome] = useState("");
  const tasks = useSyncExternalStore(subscribeTasks, getTasksSnapshot, getTasksSnapshot);
  const taskRunning = tasks["duplicates"]?.state === "running";
  const busy = localBusy || taskRunning;

  const load = () => duplicates().then(setFound, (e: Error) => setError(e.message));
  useEffect(() => {
    load();
  }, [taskRunning]);

  async function act(label: string, work: () => Promise<unknown>, done: string, doneLabel: string) {
    setLocalBusy(true);
    setError(null);
    setOutcome("");
    try {
      await runBackgroundTask("duplicates", label, "/duplicates", work, doneLabel);
      setOutcome(done);
      await load();
    } catch (e) {
      setError((e as Error).message);
    }
    setLocalBusy(false);
  }

  const keep = (kept: Thing, other: Thing) =>
    act("Merging things…", () => mergeThings(kept.id, other.id),
      `“${other.name}” is now part of “${kept.name}”. Merged can undo it.`, "Things merged");

  const tabs: [Tab, string, number][] = found
    ? [["things", "Things", found.things.length], ["items", "Items", found.items.length], ["merged", "Merged", found.merged.length]]
    : [];

  return (
    <Page
      width="wide"
      title="Duplicates"
      lead="Things and items that may be the same, found by name, meaning and wording. Nothing merges by itself: keep one thing and the other’s names, codes and connections move to it."
    >
      {error && <Problem title={found ? "That didn’t go through" : "Duplicates cannot be loaded"}>{error}</Problem>}

      {!found ? (
        !error && <Loading>Looking for duplicates… this can take half a minute.</Loading>
      ) : (
        <>
          <div className={x.choice} role="group" aria-label="Which duplicates">
            {tabs.map(([t, label, n]) => (
              <button key={t} type="button" aria-pressed={tab === t} onClick={() => setTab(t)}>
                {label} <span className={x.count}>{n}</span>
              </button>
            ))}
          </div>
          <p role="status" className={x.outcome}>{outcome}</p>

          {tab === "things" && (found.things.length === 0 ? (
            <Empty title="No things look the same">Two things the same people read appear here when they share a name or mean nearly the same.</Empty>
          ) : (
            <>
              <p className={x.listHint}>Only things the same people read are paired: merging never shows anyone a name they could not read.</p>
              <ul className={x.queue} aria-label="Things that may be the same">
                {found.things.map((p) => (
                  <li key={`${p.a.id}-${p.b.id}`}>
                    <div className={x.queueBody}>
                      <p className={x.queueMeta}>{[p.name && "Same name", `${pct(p.alike)} alike in meaning`].filter(Boolean).join(" · ")}</p>
                      <div className={x.pair}>
                        <ThingSide t={p.a} busy={busy} onKeep={() => keep(p.a, p.b)} />
                        <ThingSide t={p.b} busy={busy} onKeep={() => keep(p.b, p.a)} />
                      </div>
                    </div>
                  </li>
                ))}
              </ul>
            </>
          ))}

          {tab === "items" && (found.items.length === 0 ? (
            <Empty title="No items look the same">Two items appear here when most of their wording or their summaries are the same: another version of a report, or the PDF and the Word file of one text.</Empty>
          ) : (
            <>
              <p className={x.listHint}>Items are never merged: open the copy and delete it.</p>
              <ul className={x.queue} aria-label="Items that may be the same">
                {found.items.map((p) => (
                  <li key={`${p.a.id}-${p.b.id}`}>
                    <div className={x.queueBody}>
                      <p className={x.queueMeta}>{pct(p.text)} of their wording in common · summaries {pct(p.summary)} alike</p>
                      <div className={x.pair}>
                        <ItemSide item={p.a} />
                        <ItemSide item={p.b} />
                      </div>
                    </div>
                  </li>
                ))}
              </ul>
            </>
          ))}

          {tab === "merged" && (found.merged.length === 0 ? (
            <Empty title="No merges">When you merge two things, the merge is listed here so it can be undone.</Empty>
          ) : (
            <ul className={x.rows} aria-label="Merges of two things">
              {found.merged.map((m) => (
                <li key={m.id}>
                  <span className={x.grow}>
                    “{m.gone.name}” merged into <b>{m.kept?.name ?? "a thing since erased"}</b>
                    <span className={x.meta}> · {when(m.at)}</span>
                  </span>
                  <button type="button" className={`${s.btn} ${s.small}`} disabled={busy}
                    onClick={() => act("Undoing merge…", () => undoMerge(m.id), `“${m.gone.name}” is a thing of its own again.`, "Merge undone")}>
                    Undo
                  </button>
                </li>
              ))}
            </ul>
          ))}
        </>
      )}
    </Page>
  );
}

function ThingSide({ t, busy, onKeep }: { t: Thing; busy: boolean; onKeep: () => void }) {
  return (
    <div>
      <Link className={x.queueName} href={`/map?thing=${t.id}`}>{t.name}</Link>
      <p className={x.queueMeta}>
        <span className={x.tag}>{t.category}</span>
        {t.aliases.length > 0 && <span>Also: {t.aliases.join(", ")}</span>}
      </p>
      {t.description && <p className={x.preview}>{t.description}</p>}
      <button type="button" className={`${s.btn} ${s.small}`} disabled={busy} onClick={onKeep}
        aria-label={`Keep ${t.name}${t.aliases.length ? ` (also ${t.aliases.join(", ")})` : ""} and merge the other into it`}>
        Keep this one
      </button>
    </div>
  );
}

function ItemSide({ item }: { item: Item }) {
  return (
    <div>
      <Link className={x.queueName} href={`/items/${item.id}`}>{itemName(item)}</Link>
      <p className={x.queueMeta}>
        <span>{STATE_LABEL[item.state]}</span>
        {item.owner_name && <span>{item.owner_name}</span>}
        {item.history[0] && <span>added {when(item.history[0].at)}</span>}
      </p>
      {item.summary && <p className={x.preview}>{item.summary}</p>}
    </div>
  );
}
