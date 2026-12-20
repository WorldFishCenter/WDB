"use client";

import Link from "next/link";
import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { Empty, Loading, Page, Problem, Section } from "@/components/page/Page";
import { TypePicker } from "@/components/items/TypePicker";
import { refreshes, requeueStuck, reviewQueue } from "@/lib/admin";
import { editItem, itemName, moveItem, when, type ItemType, type Row } from "@/lib/items";
import { choices, matches, movedAt, NO_FILTERS, SINCE_LABEL, stuck, type Filters, type Since } from "@/lib/review";
import { getTasksSnapshot, runBackgroundTask, subscribeTasks } from "@/lib/tasksStore";
import s from "@/components/ingestion/ingest.module.scss";
import x from "@/components/items/items.module.scss";

type Tab = "pending" | "deleted";
interface Lists { pending: Row[]; deleted: Row[]; reading: Row[]; checked: Awaited<ReturnType<typeof refreshes>> }
const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

/** The admin queue: items shared with the organisation, oldest first; the deleted ones; admin tools. */
export default function ReviewPage() {
  const [lists, setLists] = useState<Lists | null>(null);
  const [tab, setTab] = useState<Tab>("pending");
  const [filters, setFilters] = useState<Filters>(NO_FILTERS);
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const [localBusy, setLocalBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [outcome, setOutcome] = useState("");
  const [failed, setFailed] = useState<{ name: string; error: string }[]>([]);
  const [requeued, setRequeued] = useState<number | null>(null);
  const tasks = useSyncExternalStore(subscribeTasks, getTasksSnapshot, getTasksSnapshot);
  const taskRunning = tasks["review"]?.state === "running";
  const busy = localBusy || taskRunning;

  const load = () =>
    Promise.all([reviewQueue(), reviewQueue("deleted"), reviewQueue("processing"), refreshes()]).then(
      ([pending, deleted, reading, checked]) => setLists({ pending, deleted, reading, checked }),
      (e: Error) => setError(e.message),
    );
  useEffect(() => {
    load();
  }, [taskRunning]);

  async function run(label: string, work: () => Promise<unknown>, doneLabel?: string) {
    setLocalBusy(true);
    setError(null);
    try {
      await runBackgroundTask("review", label, "/review", work, doneLabel);
      await load();
    } catch (e) {
      setError((e as Error).message);
    }
    setLocalBusy(false);
  }

  const shown = lists?.pending.filter((r) => matches(r, filters)) ?? [];
  const chosen = shown.filter((r) => picked.has(r.id));

  /** Each item is its own approval (one gate move, kept in its history); one that fails stays selected. */
  const approve = () =>
    run(
      `Approving ${plural(chosen.length, "item")}…`,
      async () => {
        const results = await Promise.allSettled(chosen.map((r) => moveItem(r.id, "approve")));
        const bad = chosen.flatMap((r, i) => {
          const res = results[i];
          return res.status === "rejected" ? [{ id: r.id, name: itemName(r), error: (res.reason as Error).message }] : [];
        });
        setFailed(bad);
        setPicked(new Set(bad.map((b) => b.id)));
        const ok = chosen.length - bad.length;
        setOutcome(ok ? `${plural(ok, "item")} approved: everyone in the organisation can now see ${ok === 1 ? "it" : "them"}.` : "");
      },
      "Review updated",
    );

  const toggle = (id: string) =>
    setPicked((p) => {
      const next = new Set(p);
      if (!next.delete(id)) next.add(id);
      return next;
    });

  return (
    <Page
      title="Review"
      lead="What people share with the organisation waits here until an admin approves it. Approve several at once, or open one to return it with a reason."
    >
      {error && <Problem title={lists ? "That didn’t go through" : "The queue cannot be loaded"}>{error}</Problem>}

      {!lists ? (
        !error && <Loading />
      ) : (
        <>
          <div className={x.choice} role="group" aria-label="Which items">
            <button type="button" aria-pressed={tab === "pending"} onClick={() => setTab("pending")}>
              To review <span className={x.count}>{lists.pending.length}</span>
            </button>
            <button type="button" aria-pressed={tab === "deleted"} onClick={() => setTab("deleted")}>
              Deleted <span className={x.count}>{lists.deleted.length}</span>
            </button>
          </div>

          {tab === "pending" ? (
            lists.pending.length === 0 ? (
              <Empty title="Nothing to review">
                When someone shares an item with the organisation, it waits here until an admin approves it.
              </Empty>
            ) : (
              <>
                <FilterBar rows={lists.pending} filters={filters} onChange={setFilters} shown={shown.length} />
                <p role="status" className={x.outcome}>{outcome}</p>
                {failed.length > 0 && (
                  <Problem title={`${plural(failed.length, "item")} could not be approved`}>
                    {failed.map((f) => `${f.name}: ${f.error}`).join(" ")} {failed.length === 1 ? "It is" : "They are"} still selected.
                  </Problem>
                )}
                {shown.length === 0 ? (
                  <Empty title="No item matches these filters"
                    action={<button type="button" className={s.btn} onClick={() => setFilters(NO_FILTERS)}>Clear filters</button>} />
                ) : (
                  <>
                    <SelectBar shown={shown} chosen={chosen} busy={busy}
                      onAll={(on) => setPicked(new Set(on ? shown.map((r) => r.id) : []))} onApprove={approve} />
                    <ul className={x.queue} aria-label="Items to review">
                      {shown.map((r) => (
                        <QueueRow key={r.id} row={r} moved="shared" busy={busy}
                          picked={picked.has(r.id)} onPick={() => toggle(r.id)}
                          onRetype={(type) => run("Updating type…", () => editItem(r.id, { type }))} />
                      ))}
                    </ul>
                  </>
                )}
              </>
            )
          ) : lists.deleted.length === 0 ? (
            <Empty title="Nothing deleted">Deleted items wait here until an admin restores them or erases them for good.</Empty>
          ) : (
            <>
              <p className={x.listHint}>Out of answers and every list. Open one to restore it or erase it for good.</p>
              <ul className={x.queue} aria-label="Deleted items">
                {lists.deleted.map((r) => <QueueRow key={r.id} row={r} moved="deleted" busy={busy} />)}
              </ul>
            </>
          )}

          <AdminTools reading={lists.reading} checked={lists.checked} busy={busy} requeued={requeued}
            onRequeue={() => run("Re-queuing stuck items…", async () => setRequeued((await requeueStuck()).requeued.length), "Stuck items re-queued")} />
        </>
      )}
    </Page>
  );
}

function FilterBar({ rows, filters, onChange, shown }: {
  rows: Row[];
  filters: Filters;
  onChange: (f: Filters) => void;
  shown: number;
}) {
  const set = (f: Partial<Filters>) => onChange({ ...filters, ...f });
  const types = choices(rows, (r) => r.type ?? "", (r) => r.type ?? "");
  const people = choices(rows, (r) => r.owner, (r) => r.owner_name || r.owner);
  return (
    <div className={x.filters} role="group" aria-label="Filter the items to review">
      <label>
        Type
        <select className={x.filterSelect} value={filters.type} onChange={(e) => set({ type: e.target.value as ItemType | "" })}>
          <option value="">All types</option>
          {types.map((t) => <option key={t.value} value={t.value}>{t.label} ({t.n})</option>)}
        </select>
      </label>
      <label>
        Shared by
        <select className={x.filterSelect} value={filters.who} onChange={(e) => set({ who: e.target.value })}>
          <option value="">Anyone</option>
          {people.map((p) => <option key={p.value} value={p.value}>{p.label} ({p.n})</option>)}
        </select>
      </label>
      <label>
        Shared
        <select className={x.filterSelect} value={filters.since} onChange={(e) => set({ since: e.target.value as Since })}>
          {(Object.keys(SINCE_LABEL) as Since[]).map((k) => <option key={k} value={k}>{SINCE_LABEL[k]}</option>)}
        </select>
      </label>
      {(filters.type || filters.who || filters.since !== "any") && (
        <p className={x.filterCount}>
          {shown} of {rows.length} shown
          <button type="button" className={s.textBtn} onClick={() => onChange(NO_FILTERS)}>Clear filters</button>
        </p>
      )}
    </div>
  );
}

function SelectBar({ shown, chosen, busy, onAll, onApprove }: {
  shown: Row[];
  chosen: Row[];
  busy: boolean;
  onAll: (on: boolean) => void;
  onApprove: () => void;
}) {
  const all = useRef<HTMLInputElement>(null);
  const some = chosen.length > 0 && chosen.length < shown.length;
  useEffect(() => {
    if (all.current) all.current.indeterminate = some;
  }, [some]);
  return (
    <div className={x.selectBar}>
      <label className={x.pick}>
        <input ref={all} type="checkbox" checked={chosen.length === shown.length}
          onChange={(e) => onAll(e.target.checked)} />
        {chosen.length ? `${chosen.length} selected` : `Select all ${shown.length}`}
      </label>
      <button type="button" className={`${s.btn} ${s.primary}`} disabled={!chosen.length || busy} onClick={onApprove}>
        {busy && chosen.length ? "Approving…" : chosen.length ? `Approve ${plural(chosen.length, "item")}` : "Approve"}
      </button>
    </div>
  );
}

/** One item in the queue: its name, a preview of what WDB made of it, who and when; picked to approve. */
function QueueRow({ row, moved, busy, picked, onPick, onRetype }: {
  row: Row;
  moved: "shared" | "deleted";
  busy: boolean;
  picked?: boolean;
  onPick?: () => void;
  onRetype?: (type: ItemType) => void;
}) {
  const name = itemName(row);
  const last = row.history[row.history.length - 1];
  return (
    <li className={picked ? x.picked : undefined}>
      {onPick && (
        <label className={x.pick}>
          <input type="checkbox" checked={picked} onChange={onPick} aria-label={`Select ${name}`} />
        </label>
      )}
      <div className={x.queueBody}>
        <Link href={`/items/${row.id}`} className={x.queueName}>{name}</Link>
        {row.summary && <p className={x.preview}>{row.summary}</p>}
        <p className={x.queueMeta}>
          <span>by {row.owner_name || row.owner}</span>
          <span>
            {moved} <time dateTime={last.at}>{when(last.at)}</time>
            {moved === "deleted" && ` by ${last.name || last.actor}`}
          </span>
        </p>
      </div>
      {onRetype ? (
        <TypePicker item={row} canEdit={row.can.edit} busy={busy} onSave={onRetype} />
      ) : (
        <span className={x.typeText}>{row.type}</span>
      )}
    </li>
  );
}

/** What only an admin needs now and then, apart from the queue. */
function AdminTools({ reading, checked, busy, requeued, onRequeue }: {
  reading: Row[];
  checked: Lists["checked"];
  busy: boolean;
  requeued: number | null;
  onRequeue: () => void;
}) {
  const late = stuck(reading);
  return (
    <Section id="admin-tools" title="Admin tools">
      <div className={x.tools}>
        <div className={x.tool}>
          <div>
            <strong>Items stuck being read</strong>
            <p>
              An item still being read after an hour is stuck, as when WDB’s AI service was down. Reading it again starts
              over.
            </p>
            {late.length > 0 ? (
              <ul className={x.toolList}>
                {late.map((r) => (
                  <li key={r.id}>
                    <Link href={`/items/${r.id}`}>{itemName(r)}</Link>{" "}
                    <span>since {new Date(movedAt(r)).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })}</span>
                  </li>
                ))}
              </ul>
            ) : null}
            <p role="status" className={x.toolStatus}>
              {requeued !== null
                ? requeued === 0 ? "No item was stuck." : `${plural(requeued, "item is", "items are")} being read again.`
                : late.length === 0 ? "None right now." : ""}
            </p>
          </div>
          <button type="button" className={`${s.btn} ${s.small}`} disabled={busy || late.length === 0} onClick={onRequeue}>
            {late.length > 1 ? `Read ${late.length} again` : "Read again"}
          </button>
        </div>
        <div className={x.tool}>
          <div>
            <strong>Weekly link check</strong>
            <p>
              Once a week, WDB asks every link and GitHub repository whether it changed. A changed one is read again as a
              new version of the same item; one WDB could not reach keeps the version it has.
            </p>
            {checked.items.length > 0 && (
              <ul className={x.toolList}>
                {checked.items.map((r) => (
                  <li key={r.id}>
                    <Link href={`/items/${r.id}`}>{itemName(r)}</Link>{" "}
                    <span>
                      {r.refresh.outcome === "changed"
                        ? r.state === "failed" ? "changed, and its new version could not be read" : "changed: new version"
                        : `could not be reached${r.refresh.note ? `: ${r.refresh.note}` : ""}`}
                      {r.refresh.at && <> · <time dateTime={r.refresh.at}>{when(r.refresh.at)}</time></>}
                    </span>
                  </li>
                ))}
              </ul>
            )}
            <p className={x.toolStatus}>
              {!checked.last
                ? "No check has run yet."
                : `Last check ${when(checked.last)}${checked.items.length ? "." : ": nothing changed or out of reach."}`}
            </p>
          </div>
        </div>
        <div className={x.tool}>
          <div>
            <strong>New versions uploaded</strong>
            <p>
              An item’s owner, or an admin, can upload a new version of its file. It replaces the old one in answers at
              once, with no review; each one from the last 30 days is listed here.
            </p>
            {checked.uploaded.length > 0 ? (
              <ul className={x.toolList}>
                {checked.uploaded.map((r) => (
                  <li key={r.id}>
                    <Link href={`/items/${r.id}`}>{itemName(r)}</Link>{" "}
                    <span>
                      by {r.uploaded.name || r.uploaded.actor} · <time dateTime={r.uploaded.at}>{when(r.uploaded.at)}</time>
                    </span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className={x.toolStatus}>None in the last 30 days.</p>
            )}
          </div>
        </div>
      </div>
    </Section>
  );
}
