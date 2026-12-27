"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Empty, Loading, Page, Problem } from "@/components/page/Page";
import { useBackgroundAction } from "@/components/useBackgroundAction";
import {
  dismissDuplicate,
  duplicates,
  duplicatesQuery,
  mergeThings,
  removeThingAlias,
  undismissDuplicate,
  undoMerge,
  type DuplicateThing,
  type Duplicates,
} from "@/lib/admin";
import { refreshAdminCounts } from "@/lib/appRuntime";
import { itemName, STATE_LABEL, when, type Item } from "@/lib/items";
import s from "@/components/ingestion/ingest.module.scss";
import x from "@/components/items/items.module.scss";

type Tab = "things" | "items" | "merged" | "dismissed";
const pct = (n: number) => `${Math.round(n * 100)}%`;

/**
 * Admin (T51): things and items that may be one, by name, meaning and wording. Nothing merges by
 * itself: the admin keeps one thing (moving the other's names, codes and connections to it) or
 * marks the pair as not duplicates so both stay. Merged undoes a merge; Dismissed restores a pair.
 */
export default function DuplicatesPage() {
  const [found, setFound] = useState<Duplicates | null>(() => duplicatesQuery().peek() ?? null);
  const [picked, setTab] = useState<Tab | null>(null);
  // Open where the pairs are, so an empty Things tab never hides a waiting Items pair.
  const tab: Tab = picked ?? (found && !found.things.length && found.items.length ? "items" : "things");
  const [outcome, setOutcome] = useState("");

  // The page's count is fresh, so the Admin badge takes it too instead of waiting on its own check.
  const fetchDuplicates = useCallback(() => duplicates().then((d) => {
    setFound(d);
    void refreshAdminCounts();
  }), []);
  const { busy, error, reload, run } = useBackgroundAction("duplicates", "/duplicates", fetchDuplicates);
  useEffect(() => {
    void reload();
  }, [reload]);

  const act = (label: string, work: () => Promise<unknown>, done: string, doneLabel: string) => {
    setOutcome("");
    return run(async () => {
      await work();
      setOutcome(done);
    }, { label, doneLabel });
  };

  const keep = (kept: DuplicateThing, other: DuplicateThing) =>
    act("Merging things…", () => mergeThings(kept.id, other.id),
      `“${other.name}” is now part of “${kept.name}”. Merged can undo it.`, "Things merged");

  const dropAlias = (t: DuplicateThing, alias: string) =>
    act("Removing alias…", () => removeThingAlias(t.id, alias),
      `Removed alias “${alias}” from “${t.name}”.`, "Alias removed");

  const keepBoth = (kind: "thing" | "item", aId: string, aName: string, bId: string, bName: string) =>
    act("Keeping both…", () => dismissDuplicate(kind, aId, bId),
      `Kept “${aName}” and “${bName}” separate. Dismissed can restore this pair.`, "Kept separate");

  const dismissed = found?.dismissed ?? [];
  const tabs: [Tab, string, number][] = found
    ? [
      ["things", "Things", found.things.length],
      ["items", "Items", found.items.length],
      ["merged", "Merged", found.merged.length],
      ["dismissed", "Dismissed", dismissed.length],
    ]
    : [];

  return (
    <Page
      width="wide"
      title="Duplicates"
      lead="Things and items that may be the same, found by name, meaning and wording. Nothing merges by itself: keep one to merge them, or keep both separate."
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
            <Empty title="No things look the same">Two things the same people read appear here when they look like the same real-world entity.</Empty>
          ) : (
            <>
              <p className={x.listHint}>Only things the same people read are paired: merging never shows anyone a name they could not read.</p>
              <ul className={x.queue} aria-label="Things that may be the same">
                {found.things.map((p) => (
                  <li key={`${p.a.id}-${p.b.id}`}>
                    <div className={x.queueBody}>
                      <div className={x.pairHead}>
                        <p className={x.queueMeta}>
                          {[p.name && "Same name", `${pct(p.alike)} alike in meaning`, p.reason].filter(Boolean).join(" · ")}
                        </p>
                        <button
                          type="button"
                          className={`${s.btn} ${s.small}`}
                          disabled={busy}
                          onClick={() => keepBoth("thing", p.a.id, p.a.name, p.b.id, p.b.name)}
                        >
                          Not duplicates — keep both
                        </button>
                      </div>
                      <div className={x.pair}>
                        <ThingSide t={p.a} busy={busy} onKeep={() => keep(p.a, p.b)} onRemoveAlias={(a) => dropAlias(p.a, a)} />
                        <ThingSide t={p.b} busy={busy} onKeep={() => keep(p.b, p.a)} onRemoveAlias={(a) => dropAlias(p.b, a)} />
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
              <p className={x.listHint}>Items are never merged: open a duplicate copy to delete it, or mark the pair as not duplicates.</p>
              <ul className={x.queue} aria-label="Items that may be the same">
                {found.items.map((p) => (
                  <li key={`${p.a.id}-${p.b.id}`}>
                    <div className={x.queueBody}>
                      <div className={x.pairHead}>
                        <p className={x.queueMeta}>{pct(p.text)} of their wording in common · summaries {pct(p.summary)} alike</p>
                        <button
                          type="button"
                          className={`${s.btn} ${s.small}`}
                          disabled={busy}
                          onClick={() => keepBoth("item", p.a.id, itemName(p.a), p.b.id, itemName(p.b))}
                        >
                          Not duplicates — keep both
                        </button>
                      </div>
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

          {tab === "dismissed" && (dismissed.length === 0 ? (
            <Empty title="No dismissed pairs">Pairs you mark as not duplicates are kept here in case you want to review them again.</Empty>
          ) : (
            <ul className={x.rows} aria-label="Pairs kept separate">
              {dismissed.map((d) => (
                <li key={d.id}>
                  <span className={x.grow}>
                    <b>{d.a.name}</b> and <b>{d.b.name}</b>
                    {d.a.category && <span className={x.meta}> · {d.a.category}</span>}
                    <span className={x.meta}> · kept separate {when(d.at)}</span>
                  </span>
                  <button type="button" className={`${s.btn} ${s.small}`} disabled={busy}
                    onClick={() => act("Restoring pair…", () => undismissDuplicate(d.id), `“${d.a.name}” and “${d.b.name}” can be reviewed again.`, "Pair restored")}>
                    Restore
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

function ThingSide({
  t,
  busy,
  onKeep,
  onRemoveAlias,
}: {
  t: DuplicateThing;
  busy: boolean;
  onKeep: () => void;
  onRemoveAlias: (alias: string) => void;
}) {
  return (
    <div>
      <Link className={x.queueName} href={`/map?thing=${t.id}`}>{t.name}</Link>
      <p className={x.queueMeta}>
        <span className={x.tag}>{t.category}</span>
        {typeof t.items === "number" && (
          <span>{t.items === 1 ? "1 item" : `${t.items} items`}</span>
        )}
        {t.codes.map((code) => (
          <code key={code} className={x.codeTag}>{code}</code>
        ))}
      </p>
      {t.aliases.length > 0 && (
        <div className={x.aliasList} aria-label={`Aliases for ${t.name}`}>
          <span className={x.aliasLead}>Also:</span>
          {t.aliases.map((alias) => (
            <span key={alias} className={x.aliasChip}>
              {alias}
              <button
                type="button"
                className={x.aliasRemove}
                disabled={busy}
                aria-label={`Remove alias ${alias} from ${t.name}`}
                title={`Remove alias “${alias}”`}
                onClick={() => onRemoveAlias(alias)}
              >
                ×
              </button>
            </span>
          ))}
        </div>
      )}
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
