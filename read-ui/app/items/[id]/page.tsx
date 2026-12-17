"use client";

import { use, useCallback, useEffect, useState } from "react";
import { Header } from "@/components/Header";
import { ConsultAbout } from "@/components/consult/ConsultAbout";
import {
  editItem, itemName, itemPage, moveItem, removeLink, STATE_LABEL, undoMerge, when,
  type ItemPage, type Kind,
} from "@/lib/items";
import s from "@/components/ingestion/ingest.module.scss";
import x from "@/components/items/items.module.scss";

const KINDS: Kind[] = ["document", "dataset", "note", "idea"];

/** One item: what WDB made of it, what it is about and connects, and what its owner or an admin can do. */
export default function ItemPageView({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const [page, setPage] = useState<ItemPage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => itemPage(id).then(setPage, (e: Error) => setError(e.message)), [id]);
  useEffect(() => {
    load();
  }, [load]);

  // Processing runs after the item is added: look again until it is done.
  const processing = page?.item.state === "processing";
  useEffect(() => {
    if (!processing) return;
    const timer = setInterval(load, 3000);
    return () => clearInterval(timer);
  }, [processing, load]);

  async function act(run: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await run();
      await load();
    } catch (e) {
      setError((e as Error).message);
    }
    setBusy(false);
  }

  if (!page) {
    return (
      <>
        <Header />
        <main className={`${s.page} ${x.narrow}`}>
          {error ? (
            <div className={`${s.notice} ${s.noticeDanger}`} role="alert">
              <strong>This item cannot be opened</strong>
              <p>{error}</p>
            </div>
          ) : (
            <p className={s.columnEmpty}>Loading…</p>
          )}
        </main>
      </>
    );
  }

  const { item, links, things, merges, can } = page;
  const last = item.history[item.history.length - 1];
  const name = (thingId: string) => things[thingId]?.name ?? "something no longer there";
  const about = links.filter((l) => l.relation === "about");
  const relations = links.filter((l) => l.relation !== "about");

  return (
    <>
      <Header />
      <main className={`${s.page} ${x.narrow}`}>
        <p className={x.meta}>
          {item.kind ?? "item"} · <span className={x.tag}>{STATE_LABEL[item.state]}</span> · added{" "}
          {when(item.history[0].at)}
          {item.url && (
            <>
              {" "}· from <a href={item.url}>{item.url}</a>
            </>
          )}
        </p>

        {editing ? (
          <EditForm page={page} busy={busy} onCancel={() => setEditing(false)}
            onSave={(fields) => act(async () => { await editItem(id, fields); setEditing(false); })} />
        ) : (
          <>
            <h1 className={s.title}>{itemName(item)}</h1>
            {item.summary && <p className={s.lead}>{item.summary}</p>}
          </>
        )}

        <StateNotice state={item.state} note={last.note} />
        {error && (
          <div className={`${s.notice} ${s.noticeDanger} ${s.noticeAfter}`} role="alert">
            <strong>That didn’t go through</strong>
            <p>{error}</p>
          </div>
        )}

        <div className={x.actions}>
          {can.edit && !editing && (
            <button type="button" className={s.btn} onClick={() => setEditing(true)}>Edit</button>
          )}
          {can.share && (
            <button type="button" className={`${s.btn} ${s.primary}`} disabled={busy}
              onClick={() => act(() => moveItem(id, "share"))}>
              Share with the organisation
            </button>
          )}
        </div>

        {can.review && <Review busy={busy} act={act} id={id} />}

        {!processing && (
          <section className={x.section} aria-labelledby="about">
            <h2 id="about">What it is about</h2>
            {about.length === 0 ? (
              <p className={s.columnEmpty}>WDB found nothing specific it is about.</p>
            ) : (
              <ul className={x.rows}>
                {about.map((l) => (
                  <li key={l.id}>
                    <span className={x.grow}>
                      <b>{name(l.object)}</b> <span className={x.meta}>{things[l.object]?.category}</span>
                      {l.quote && <q className={x.quote}>{l.quote}</q>}
                    </span>
                    {can.review && <RemoveLink busy={busy} onRemove={() => act(() => removeLink(id, l.id))} />}
                  </li>
                ))}
              </ul>
            )}

            {relations.length > 0 && (
              <div className={x.section}>
                <h2>Connections it states</h2>
                <ul className={x.rows}>
                  {relations.map((l) => (
                    <li key={l.id}>
                      <span className={x.grow}>
                        <b>{name(l.subject)}</b> {l.relation} <b>{name(l.object)}</b>
                        {l.quote && <q className={x.quote}>{l.quote}</q>}
                      </span>
                      <span className={`${x.tag} ${l.basis === "inferred" ? x.inferred : ""}`}>
                        {l.basis === "inferred" ? "concluded" : "stated"}
                      </span>
                      {can.review && <RemoveLink busy={busy} onRemove={() => act(() => removeLink(id, l.id))} />}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </section>
        )}

        {item.kind === "idea" && ["private", "pending", "returned", "org"].includes(item.state) && (
          <ConsultAbout id={id} />
        )}

        {can.review && merges.length > 0 && (
          <section className={x.section} aria-labelledby="merges">
            <h2 id="merges">Matched to things already known</h2>
            <ul className={x.rows}>
              {merges.map((m) => (
                <li key={m.id}>
                  <span className={x.grow}>
                    “{m.mention.name}” is <b>{name(m.thing)}</b>
                    <span className={x.meta}>
                      {" "}· {m.method === "code" ? "same standard code" : "judged the same by Claude"}
                    </span>
                  </span>
                  <button type="button" className={`${s.btn} ${s.small}`} disabled={busy}
                    onClick={() => act(() => undoMerge(m.id))}>
                    Not the same: undo
                  </button>
                </li>
              ))}
            </ul>
          </section>
        )}

        <section className={x.section} aria-labelledby="history">
          <h2 id="history">History</h2>
          <ul className={s.history}>
            {item.history.map((h, i) => (
              <li key={i}>
                <time dateTime={h.at}>{when(h.at)}</time>
                <span>
                  {STATE_LABEL[h.state]} · {h.name || h.actor}
                  {h.note && <span className={s.historyNote}>{h.note}</span>}
                </span>
              </li>
            ))}
          </ul>
        </section>
      </main>
    </>
  );
}

function StateNotice({ state, note }: { state: string; note: string | null }) {
  const says: Record<string, [string, string] | undefined> = {
    processing: ["WDB is reading it", "It writes a summary and finds what it is about. This takes a minute or two."],
    private: ["Only you can see this", "Admins can too. Share it to offer it to the organisation."],
    pending: ["Waiting for an admin", "Once approved, everyone can find it and Ask can answer from it."],
    returned: ["An admin returned it", note ?? ""],
    failed: ["WDB could not read it", note ?? ""],
  };
  const said = says[state];
  if (!said) return null;
  const tone = state === "failed" ? s.noticeDanger : state === "returned" ? s.noticeGap : "";
  return (
    <div className={`${s.notice} ${s.noticeAfter} ${tone}`} role="status">
      <strong>{said[0]}</strong>
      {said[1] && <p>{said[1]}</p>}
    </div>
  );
}

function EditForm({ page, busy, onSave, onCancel }: {
  page: ItemPage;
  busy: boolean;
  onSave: (fields: { title: string; summary: string; kind: Kind }) => void;
  onCancel: () => void;
}) {
  const [title, setTitle] = useState(page.item.title);
  const [summary, setSummary] = useState(page.item.summary);
  const [kind, setKind] = useState<Kind>(page.item.kind ?? "document");
  return (
    <div>
      <label className={s.label} htmlFor="edit-title">Title</label>
      <input id="edit-title" className={s.field} value={title} onChange={(e) => setTitle(e.target.value)} />
      <div className={s.formGroup}>
        <label className={s.label} htmlFor="edit-summary">Summary</label>
        <textarea id="edit-summary" className={s.field} rows={5} value={summary}
          onChange={(e) => setSummary(e.target.value)} />
      </div>
      <div className={s.formGroup}>
        <label className={s.label} htmlFor="edit-kind">Kind</label>
        <select id="edit-kind" className={s.select} value={kind} onChange={(e) => setKind(e.target.value as Kind)}>
          {KINDS.map((k) => <option key={k} value={k}>{k}</option>)}
        </select>
      </div>
      <div className={x.actions}>
        <button type="button" className={`${s.btn} ${s.primary}`} disabled={busy}
          onClick={() => onSave({ title, summary, kind })}>
          Save
        </button>
        <button type="button" className={s.btn} onClick={onCancel}>Cancel</button>
      </div>
    </div>
  );
}

function Review({ id, busy, act }: { id: string; busy: boolean; act: (run: () => Promise<unknown>) => void }) {
  const [reason, setReason] = useState("");
  return (
    <section className={`${s.notice} ${s.noticeAfter}`} aria-labelledby="review">
      <strong id="review">Your review</strong>
      <p>Check the summary and the links below; remove any that are wrong, then approve or return it.</p>
      <div className={x.actions}>
        <button type="button" className={`${s.btn} ${s.primary}`} disabled={busy}
          onClick={() => act(() => moveItem(id, "approve"))}>
          Approve into the organisation
        </button>
      </div>
      <div className={s.formGroup}>
        <label className={s.label} htmlFor="return-reason">
          Or return it with a reason
          <span className={s.labelHint}>Its owner sees this and can share it again.</span>
        </label>
        <textarea id="return-reason" className={`${s.field} ${s.fieldSans}`} rows={3} value={reason}
          onChange={(e) => setReason(e.target.value)} />
        <div className={x.actions}>
          <button type="button" className={s.btn} disabled={busy || !reason.trim()}
            onClick={() => act(() => moveItem(id, "return", reason))}>
            Return to its owner
          </button>
        </div>
      </div>
    </section>
  );
}

function RemoveLink({ busy, onRemove }: { busy: boolean; onRemove: () => void }) {
  return (
    <button type="button" className={`${s.btn} ${s.small} ${s.danger}`} disabled={busy} onClick={onRemove}>
      Remove
    </button>
  );
}
